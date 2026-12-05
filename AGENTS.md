# wallpapi

## Agent skills

- **Issue tracker**: beads (`bd`); `wallpapi-<N>` is old GitHub issue `#<N>`, and a merged PR closes no bead.
  Pull requests stay on GitHub: prefix `gh` with `GH_TOKEN=$(gh auth token --user CJohnsonPeart25)`, never
  `gh auth switch`. Commit identity is pinned in the local git config. See `docs/agents/issue-tracker.md`.
- **Triage labels**: five roles, each label its role name. See `docs/agents/triage-labels.md`.
- **Domain docs**: `CONTEXT.md` and `docs/adr/` at the root. See `docs/agents/domain.md`.
- **Delivery**: one agent per issue in its own worktree; PR shape, review note, lead review, numbers assigned
  before dispatch. See `docs/agents/delivery.md`.
- **Environment**: running the checks, the hooks, file writes, line length, the smoke test, a real boot. See
  `docs/agents/environment.md`; it is short enough to paste into a brief.

## Stack

Locked. The original spec issue lists it under "Technology"; if the two disagree, the spec wins.

- **Python 3.14+** with `uv`; every command runs through `uv run`.
- **FastAPI** on `127.0.0.1` only; Jinja, `{% include %}` partials and one `{% extends "base.html" %}` shell.
  A fragment htmx swaps in extends nothing. htmx vendored locally, no JavaScript build step.
- **Pico CSS 2.1.1** (`pico.indigo.min.css`, the default class-based build) and **Alpine.js 3.17.4**
  (`alpine.min.js`, the `cdn.min.js` build, loaded `defer`), both vendored into `web/static/` byte for byte
  with their licence headers, like htmx. Pico is the base and `base.css` is what Pico cannot say — ADR 0014.
  `scripts/vendor_assets.py` alone records each file's URL and SHA-256: upgrade by editing it and running
  `uv run python scripts/vendor_assets.py`. `.gitattributes` stops checkout rewriting them.
- **Synchronous throughout** (ADR 0001): `httpx2.Client`, standard library `sqlite3`, background work on
  `threading.Thread`s started in the FastAPI lifespan. Migrations are `user_version` plus numbered steps.
- **onnxruntime** with **pillow** for the **Similarity provider** (ADR 0013): CPU, image tower only, the maths
  in `taste/`, the model fetched once by wallpapi into `~/.wallpapi/models/` and checksummed.
- **`taste/`**, a folder inside wallpapi, holds the **Taste engine** as code only: data in, data out, no file,
  connection, thread or network call. It imports nothing from the rest of wallpapi, and a test reading the
  imports with `ast` fails if it does. wallpapi conforms to its data shapes and owns every table and thread.
- **Pydantic at the edges only**; dataclasses and enums inside. **pytest**, **pyright** strict, **ruff**.
- Excluded: TypeScript/React/Svelte, SQLAlchemy/Alembic, pydantic-settings, FastHTML, Electron/Tauri, vector DBs.

What the page does to the server is an htmx attribute; what can be CSS is CSS. `web/static/wallpapi.js` sizes
the **Batch** grid and nothing else. Alpine owns four inline `x-data` islands (the preview `<dialog>`, the
**Mix** dropdown, the theme button, each settings **Mix** row's total), never on markup htmx replaces. A key
is an htmx trigger on its control, `keydown[key=='0'&&{{ key_guard }}] from:body` with the guard from
`key_guard.html`; F, the number keys, 0 and Enter all bind this way.

Run **single-worker**: `--workers N` is N refill threads and N writers on one SQLite file. The commands
`reset-pool`, `evaluate` and `verify-log` build without the background loops, so they run beside a server;
`evaluate` replays the **Evidence log** read-only to test a candidate `--radius`, `--decay` or `--decided`
set, and `verify-log` re-hashes it read-only to find any **Judgement** edited behind its triggers.

## Done

`uv run lefthook run ci` exits 0: `ruff check`, `ruff format`, `pyright` strict and `pytest`, the smoke test
that serves every page among them. The lefthook hooks and CI run them, so nobody re-runs them by hand. No test
touches the network. Beyond them:

- A change to the draw's cost puts the `scripts/bench_draw.py` before-and-after table in its PR.
- A real boot runs when the brief asks for one.
- What no check can measure, such as how a page looks, is named in the review note for the human.

## Invariants

Design intent no test can hold. Numbers are stable and never reused, because ADRs cite them. Retired:
1 -> 14 (ADR 0019); 3 -> `storage.py`; 5 -> `evidence_log.py`, `pool.py`, `batches.py`, `library.py`; 6, 7 ->
`batches.py`; 8 -> `thumbnails.py`; 11 -> ADR 0005 and Traps; 13 -> ADR 0013.

- **2. Scores are never stored.** Always derived from the **Evidence log** in one array operation over the
  whole **Pool**: `similarities(pool, decided)` is a **Pool** x decided matrix, never pairwise and never
  **Pool** x **Pool**. A pairwise call means a Python loop per **Batch**, which tempts caching. Covers:
  `taste/clip.py`, `similarity.py`. ADR 0007.
- **4. The Evidence log is append-only and the latest recorded time decides.** A screen answered is one
  **Judgement**, nothing in it is updated or deleted, and an exact tie in time falls to the lower id. The rule
  and its example cases live in `taste/`; the Evidence log module's one SQL fragment, which **History** pages
  with and ranking reads, is tested against those cases. Build on them. A submitted **Batch** is never
  retracted. ADR 0015, ADR 0027.
- **9. The Library is confined.** Every write and deletion goes through `library.confined_to_library` and
  uses the path it returns. Deletion targets only a recorded path, tolerates it being gone, and unlinks
  regular files only; a recorded path that fails the guard is dropped from the record and left on disk.
  ADR 0006.
- **10. Library writes are atomic**: `files.write_atomically`, a temp file beside the confined destination,
  then `os.replace`.
- **12. Every wait is cancellable**: `stop_event.wait(n)`, never `time.sleep(n)`, and the HTTP timeout below
  the shutdown join timeout, or shutdown hangs on a thread stuck mid-request. Covers: `background.py`, the
  loops in `pool.py`, `similarity.py`, `thumbnails.py` and `rotation.py`, the HTTP timeouts in
  `wallhaven.py`, `library.py` and `similarity.py`, and the join timeouts `compose.py` passes.
- **14. Modules have their own seams.** Every module exposes a small interface taking a connection and its
  collaborators; `taste/` takes data, not a connection, and is tested with plain data. Tests build one
  module with a real in-memory database and fake only the external collaborator it talks to: the Wallhaven
  client, the **Library** writer, the clock or the embedder.
  `compose.py` is the only place that knows the whole graph; `workflows.py` owns every write transaction and
  its post-commit tail and decides nothing about the data. ADR 0019.

## Traps

- `atleast` is a minimum resolution, `resolutions` exact-match. `ratios` buckets (a 3440x1440 is 2.39,
  served as `21x9`), so the local check is a band, `RATIO_TOLERANCE`, not equality.
- `q=like:<id>` finds lookalikes: sort by `relevance` (not the default `date_added`) and cap the walk.
- `meta.seed` stops repeats within one walk only. `meta.last_page` is no stop condition; an empty page is.
  Listings are 24 a page.
- A 429 raises `RateLimited`, the only failure told apart. `Retry-After` is parsed as seconds only.
- **45 API calls a minute is counted across the machine.** `wait_needed` sees one process, so the refill
  paces itself at the **API budget** (default 35) and holds a minute when `X-RateLimit-Remaining` says the
  rest is used (ADR 0020). Any other API caller shares the refill's limiter. Image hosts have no published
  limit; throttle them modestly.
- No API key: purity is fixed to SFW.
- `create_app(modules, refill=True)` starts the four background loops (`compose.background_loops`), off by
  default so no test starts one. `build_app` in `main.py` is the only caller that turns it on, and is
  untested: lose that line and nothing fills, and nothing rotates.

## Deferred decisions

Decided, not built. Defer explicitly; do not quietly forget.

- Saying a **Library** write failed *at submission*: `workflows.submit` discards `Library.reconcile`'s report.
- Caching full-resolution images: never. The preview loads `full_url` from Wallhaven (ADR 0003).
- Restarting a dead refill thread: no supervisor until something is seen to kill one.
- Throttling full-resolution fetches: needs **Favourite** downloads off the request thread first.
- Renaming a **Mix**: delete and add covers it; a rename must move `active_mix` in the same transaction.
- **Evidence log** backup: `VACUUM INTO`, the database being one file.
- Evicting a thumbnail on a **History** edit: the next submission's eviction picks it up (`thumbnails.py`).
- Fading old **Verdicts** and **Wear**: a half-life in **Judgements** since, not time; nothing real to tune
  either against yet (ADR 0028).
- Showing decided **Wallpapers** again: must answer near-duplicates; dormant pre-marking waits for it.
- **Dud** build-up in the **Pool**: for now, **Ignore** a page of them and submit, or reset the **Pool**
  (from Settings, or `reset-pool` then a restart so a spent **Shape** is searched again; ADR 0025,
  ADR 0032). Not **Ban**: it spreads −100 and grows the **Dud** zone (ADR 0023).
- A **Shape** that runs dry: spent until a restart, an edit of it or a **Pool reset** from Settings;
  vjs.9's rest until the next day replaces it, and its ceiling the even share (ADR 0032).
- An outlier guard on the varied **Unknown** draw: the learning loop is the guard for now (ADR 0018).
