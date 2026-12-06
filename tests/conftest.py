"""Rigs for the tests, and the guard that keeps them off the network.

A test of one module's rule builds that module over an in-memory database with a fake only for its external
collaborator (invariant 14, ADR 0019), as `library_rig` and `batches_rig` do. `make_harness` composes every
module the way the routes do, and is for tests whose subject is a workflow (a transaction across modules, or
what follows its commit), for the web and command tests and for the background threads; `test_rigs.py` holds
that list.
The reaches past the modules here are two. One is the raw connection the migration tests need, because
nothing the modules offer can produce an older database's rows or a Clearance any more. The other is
`decided_wallpapers`, an oracle that reads the log's tables in its own SQL, sharing no rule with
`evidence_log`.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import socket
import sqlite3
import subprocess
import threading
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from numpy.typing import NDArray

from tests.fakes import (
    THUMBNAIL_BYTES,
    FakeClock,
    FakeDesktop,
    FakeLibraryWriter,
    FakeSimilarities,
    FakeWallhavenClient,
    MemoryStore,
    ModelOnDisk,
    StubEmbed,
    catalogue_of,
)
from wallpapi import batches, evidence_log, lineup, pool, settings, storage, workflows
from wallpapi.batches import Batch, Batches, SubmissionRefused, Submitted
from wallpapi.compose import Modules, compose
from wallpapi.desktop import Display
from wallpapi.evidence_log import HistoryEntry, HistoryRefused, Theme
from wallpapi.library import FavouriteDownload, Library, LibraryReconciliation, LibraryWriter
from wallpapi.lineup import Champion, Gauntleted, Lineup, LineupRefused, Lineups, Ordered, Picked
from wallpapi.model import Verdict, Wallpaper
from wallpapi.pool import RefillStatus, RefillStrategy
from wallpapi.similarity import EMBED_BATCH, Embeddings
from wallpapi.taste.clock import Clock
from wallpapi.taste.gauntlet import GAUNTLET_V1
from wallpapi.taste.judgement import Judgement, Shown
from wallpapi.taste.order import ORDER_V1
from wallpapi.taste.pick import PICK_V1
from wallpapi.taste.rng import SeededRandom
from wallpapi.taste.verdict_grid import VERDICT_GRID_V0, VERDICT_GRID_V1, LegacyEntry, LegacyTileResponse
from wallpapi.web.app import create_app

FIXED_NOW = dt.datetime(2026, 9, 24, 11, 30, 0, tzinfo=dt.UTC)

SOURCE = Path(__file__).resolve().parent.parent / "src" / "wallpapi"
"""The package's source, for the tests that read it rather than run it."""

LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
"""Allowed through the socket guard: every `TestClient` on Windows makes one loopback `connect` for
asyncio's self-pipe, so a guard that refused it would refuse the whole web suite."""


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Refuse every connection and name lookup that is not loopback, and fail the test at teardown if one
    was tried. Recorded as well as refused, because the background loops catch every error: an attempt
    made on the refill thread would otherwise pass silently."""
    attempts: list[str] = []
    connect, connect_ex, getaddrinfo = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def refuse(address: object) -> None:
        described = repr(address)
        host = address[0] if isinstance(address, tuple) else address  # pyright: ignore[reportUnknownVariableType]
        if isinstance(host, str) and host not in LOOPBACK:
            attempts.append(described)
            raise OSError(f"tests do not touch the network: {described}")

    def guarded_connect(self: socket.socket, address: object) -> None:
        refuse(address)
        connect(self, address)  # pyright: ignore[reportArgumentType]

    def guarded_connect_ex(self: socket.socket, address: object) -> int:
        refuse(address)
        return connect_ex(self, address)  # pyright: ignore[reportArgumentType]

    def guarded_getaddrinfo(host: object, *args: object, **kwargs: object) -> object:
        refuse((host,))
        return getaddrinfo(host, *args, **kwargs)  # pyright: ignore[reportArgumentType, reportCallIssue]

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    yield attempts
    assert not attempts, f"a test tried to reach the network: {attempts}"


@dataclass
class Harness:
    """The composed modules plus the fakes behind them, so tests can assert on both sides of the seam."""

    modules: Modules
    wallhaven: FakeWallhavenClient
    library: FakeLibraryWriter
    """The fake the **Library** writes through, unless `make_harness` was handed a real writer."""
    similarity: FakeSimilarities
    """The matrix `embeddings` falls back to: every pair, unless a test stores vectors in `store`."""
    embeddings: Embeddings
    store: MemoryStore
    embed: StubEmbed
    model: ModelOnDisk
    clock: FakeClock
    desktop: FakeDesktop

    def connect(self) -> sqlite3.Connection:
        """This thread's connection, as the routes and workflows get it."""
        return self.modules.connect()

    @contextmanager
    def write(self) -> Generator[sqlite3.Connection]:
        """One write transaction, for a test calling a module function that takes the write handle."""
        with storage.write(self.connect()) as write:
            yield write

    def fill_pool(self, steps: int = 1) -> None:
        """Run the refill by hand, `steps` **API calls** worth. Never the thread."""
        for _ in range(steps):
            self.modules.refill.step()


def make_harness(
    db_path: Path,
    *,
    catalogue: Sequence[Wallpaper] | None = None,
    now: dt.datetime = FIXED_NOW,
    seed: int = 1,
    search_seed: str | None = None,
    page_size: int = 24,
    thumbnail_bytes: bytes = THUMBNAIL_BYTES,
    fail_from_call: int | None = None,
    rate_limited_calls: int = 0,
    retry_after: float | None = None,
    like_results: Mapping[str, Sequence[Wallpaper]] | None = None,
    fill_pool: int = 1,
    similarities: dict[tuple[str, str], float] | None = None,
    vectors: Mapping[str, NDArray[np.float32]] | None = None,
    embed_batch: int = EMBED_BATCH,
    library: LibraryWriter | None = None,
    displays: Sequence[Display] = (),
) -> Harness:
    """Build the modules over `db_path`, with `fill_pool` refill steps already run (one page each).

    Safe to call twice on one path: that is how a restart is tested. `similarities` is
    `{(pool id, decided id): value}` for the injected matrix, a **Wallpaper** against itself 1.0 and
    everything unnamed 0.0; `vectors` are **Embeddings** already stored. The model is not yet fetched, so
    the page shows the "still starting up" notice until the upkeep has caught up. `library` replaces the fake
    writer the **Library** gets, for the tests of the real one. `displays` are what the fake **Desktop**
    reports attached.
    """
    wallhaven = FakeWallhavenClient(
        catalogue_of(24) if catalogue is None else catalogue,
        seed=search_seed,
        page_size=page_size,
        thumbnail_bytes=thumbnail_bytes,
        fail_from_call=fail_from_call,
        rate_limited_calls=rate_limited_calls,
        retry_after=retry_after,
        like_results=like_results,
    )
    fake_library = FakeLibraryWriter()
    similarity = FakeSimilarities(similarities)
    store = MemoryStore(vectors)
    embed = StubEmbed()
    model = ModelOnDisk()
    embeddings = Embeddings(store, embed, model, fallback=similarity, batch=embed_batch)
    clock = FakeClock(now)
    desktop = FakeDesktop(*displays)
    modules = compose(
        db_path=db_path,
        thumbnail_dir=db_path.parent / "thumbnails",
        wallhaven=wallhaven,
        library_writer=fake_library if library is None else library,
        similarity=embeddings,
        random_source=SeededRandom(seed),
        refill_random_source=SeededRandom(seed),
        lineup_random_source=SeededRandom(seed),
        rotation_random_source=SeededRandom(seed),
        clock=clock,
        desktop=desktop,
    )
    harness = Harness(
        modules=modules,
        wallhaven=wallhaven,
        library=fake_library,
        similarity=similarity,
        embeddings=embeddings,
        store=store,
        embed=embed,
        model=model,
        clock=clock,
        desktop=desktop,
    )
    harness.fill_pool(fill_pool)
    return harness


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "wallpapi.db"


@pytest.fixture
def harness(db_path: Path) -> Harness:
    return make_harness(db_path)


@contextmanager
def serving(harness: Harness) -> Generator[TestClient]:
    """The app over `harness`, lifespan and all, with no background threads."""
    with TestClient(create_app(harness.modules)) as client:
        yield client


@pytest.fixture
def web(harness: Harness) -> Iterator[tuple[Harness, TestClient]]:
    """The default harness and a client for the app over it."""
    with serving(harness) as client:
        yield harness, client


BATCH_ID = re.compile(r'name="batch_id" value="([0-9a-f]+)"')


def batch_id_of(body: str) -> str:
    match = BATCH_ID.search(body)
    assert match is not None, "the page must carry the Batch ID it will submit"
    return match.group(1)


def favourite_ids(connection: sqlite3.Connection) -> list[str]:
    """Every **Wallpaper** that resolves to a **Favourite** now, by id: `evidence_log.favourites` without
    the time each was decided."""
    return [each.wallpaper_id for each in evidence_log.favourites(connection)]


def favourite(harness: Harness, *wallpaper_ids: str) -> None:
    """Mint a **Batch**, mark these **Favourite** and submit it. They must all be in that **Batch**."""
    batch = live(harness)
    shown = {w.id for w in batch.wallpapers}
    assert set(wallpaper_ids) <= shown, f"{set(wallpaper_ids) - shown} is not in the batch to judge"
    for wallpaper_id in wallpaper_ids:
        workflows.set_draft(harness.modules, batch.id, wallpaper_id, Verdict.FAVOURITE)
    workflows.submit(harness.modules, batch.id)


def submit_with(harness: Harness, marks: Mapping[str, Verdict | None]) -> Batch:
    """Draft `marks` against the live **Batch** and submit it. A tile left out keeps what the **Batch**
    was minted with, and `None` unmarks it."""
    batch = live(harness)
    for wallpaper_id, verdict in marks.items():
        workflows.set_draft(harness.modules, batch.id, wallpaper_id, verdict)
    workflows.submit(harness.modules, batch.id)
    return batch


def judge(harness: Harness, **marks: Verdict) -> None:
    """Give each named **Wallpaper** a **Verdict** from **History**, in the order given."""
    for wallpaper_id, verdict in marks.items():
        assert isinstance(workflows.edit_verdict(harness.modules, wallpaper_id, verdict), HistoryEntry)


def live(harness: Harness) -> Batch:
    """The live **Batch**, minted if there is none, as `/batch/next` serves it."""
    batch = harness.modules.batches.next(harness.connect())
    assert isinstance(batch, Batch), batch
    return batch


def library_symlink(link: Path, target: Path, *, directory: bool = False) -> None:
    """Make `link` a symlink to `target`, or skip: Windows needs a privilege tests cannot assume."""
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError) as unavailable:  # pragma: no cover - platform dependent
        pytest.skip(f"symlinks are not available here: {unavailable}")


def library_junction(link: Path, target: Path) -> None:
    """Make `link` a Windows directory junction to `target`, or skip.

    The symlink tests skip on an ordinary Windows account; a junction needs no privilege, is a reparse point
    just the same and `Path.resolve` follows it, so it keeps the escape case tested on the one platform
    wallpapi runs on.
    """
    if os.name != "nt":  # pragma: no cover - platform dependent
        pytest.skip("junctions are a Windows thing; the symlink tests carry this elsewhere")
    link.parent.mkdir(parents=True, exist_ok=True)
    made = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=False
    )
    if made.returncode != 0:  # pragma: no cover - platform dependent
        pytest.skip(f"junctions are not available here: {made.stderr.decode(errors='replace').strip()}")


@dataclass
class LibraryRig:
    """The **Library** over one in-memory database: **Wallpapers** admitted and **Verdicts** appended as their
    own modules do, and a writer that is the fake or the real one on `tmp_path`."""

    connection: sqlite3.Connection
    writer: LibraryWriter
    library_path: Path
    clock: FakeClock

    def __post_init__(self) -> None:
        self.library = Library(self.writer, self.clock)

    def admit(self, wallpapers: Sequence[Wallpaper]) -> None:
        with storage.write(self.connection) as write:
            pool.admit(
                write, wallpapers, settings.get(write), source=RefillStrategy.RANDOM, at=self.clock.now()
            )

    def decide(self, verdict: Verdict, *wallpaper_ids: str) -> None:
        decide(self.connection, self.clock, verdict, *wallpaper_ids)

    def reconcile(self) -> LibraryReconciliation:
        return self.library.reconcile(self.connection, self.library_path)

    def download_favourites(self) -> FavouriteDownload:
        return self.library.download_favourites(self.connection, self.library_path)


@contextmanager
def library_rig(
    tmp_path: Path, writer: LibraryWriter, wallpapers: Sequence[Wallpaper]
) -> Generator[LibraryRig]:
    """A `LibraryRig` with `wallpapers` admitted and the **Library path** at `tmp_path / "Library"`."""
    with closing(storage.connect(":memory:")) as connection:
        storage.migrate(connection)
        rig = LibraryRig(connection, writer, tmp_path / "Library", FakeClock(FIXED_NOW))
        rig.admit(wallpapers)
        yield rig


@pytest.fixture
def memory() -> Iterator[sqlite3.Connection]:
    """A migrated in-memory database, for a module whose rules need nothing but a connection."""
    with closing(storage.connect(":memory:")) as connection:
        storage.migrate(connection)
        yield connection


QUIET = RefillStatus(
    pool_size=0,
    target_size=0,
    running=False,
    last_run_at=None,
    last_error=None,
    last_error_at=None,
    last_strategy=None,
    by_strategy={RefillStrategy.RANDOM: 0, RefillStrategy.LIKE: 0},
)
"""A Refill that has neither run nor failed."""


@dataclass
class BatchesRig:
    """`Batches` over one database, with the fakes behind it: a real `Embeddings` falling back to hand-defined
    similarities, and the fake clock. **Wallpapers** are admitted, retired and decided as `pool` and
    `evidence_log` do, each in its own write."""

    connection: sqlite3.Connection
    similarity: FakeSimilarities
    clock: FakeClock
    minted: list[str] = field(default_factory=list[str])
    status: RefillStatus = QUIET

    def __post_init__(self) -> None:
        ids = count(1)

        def new_id() -> str:
            self.minted.append(f"batch-{next(ids)}")
            return self.minted[-1]

        self.store = MemoryStore()
        self.embeddings = Embeddings(self.store, StubEmbed(), ModelOnDisk(), fallback=self.similarity)
        self.batches = Batches(
            self.embeddings, lambda: self.status, self.clock, SeededRandom(1), new_id=new_id
        )

    def stock(self, wallpapers: Sequence[Wallpaper]) -> None:
        """Admit `wallpapers` to the **Pool**, as the Refill does."""
        with storage.write(self.connection) as write:
            pool.admit(
                write, wallpapers, settings.get(write), source=RefillStrategy.RANDOM, at=self.clock.now()
            )

    def retire(self, *wallpaper_ids: str) -> None:
        """Take them out of the **Pool**, as a submission does."""
        with storage.write(self.connection) as write:
            pool.retire(write, wallpaper_ids)

    def decide(self, verdict: Verdict, *wallpaper_ids: str) -> None:
        """Record `verdict` for each, outside any **Batch**. They stay in the **Pool**; `retire` them to stand
        for a submission."""
        decide(self.connection, self.clock, verdict, *wallpaper_ids)

    def edit(self, wallpaper_id: str, verdict: Verdict) -> HistoryEntry | HistoryRefused:
        """A **History** edit, which takes nothing out of the **Pool**."""
        with storage.write(self.connection) as write:
            return evidence_log.edit(write, wallpaper_id, verdict, clock=self.clock)

    def open_model(self, nowhere: Path) -> None:
        """Open the similarity model, as the similarity thread does, with no thumbnails to embed."""
        self.embeddings.catch_up(nowhere, threading.Event())

    def configure(self, **fields: object) -> None:
        with storage.write(self.connection) as write:
            assert isinstance(settings.update(write, **fields), settings.Settings)

    def next(self) -> Batch:
        """The live **Batch**, minted if there is none, as `/batch/next` serves it after an answer."""
        batch = self.batches.next(self.connection)
        assert isinstance(batch, Batch), batch
        return batch

    def fresh(self) -> Batch:
        """A new **Batch** replacing the live one, as `/batch` serves a visit."""
        batch = self.batches.fresh(self.connection)
        assert isinstance(batch, Batch), batch
        return batch

    def batch_rows(self) -> int:
        return int(self.connection.execute("SELECT COUNT(*) FROM batches").fetchone()[0])

    def set_draft(
        self, batch_id: str, wallpaper_id: str, verdict: Verdict | None
    ) -> Batch | SubmissionRefused:
        with storage.write(self.connection) as write:
            return batches.set_draft(write, batch_id, wallpaper_id, verdict)

    def set_all_drafts(self, batch_id: str, verdict: Verdict | None) -> Batch | SubmissionRefused:
        with storage.write(self.connection) as write:
            return batches.set_all_drafts(write, batch_id, verdict)

    def open_preview(self, batch_id: str, wallpaper_id: str) -> Batch | SubmissionRefused:
        with storage.write(self.connection) as write:
            return batches.open_preview(write, batch_id, wallpaper_id)

    def submit(self, batch_id: str) -> Submitted | SubmissionRefused:
        with storage.write(self.connection) as write:
            return self.batches.submit(write, batch_id)

    def skip(self, batch_id: str) -> SubmissionRefused | None:
        with storage.write(self.connection) as write:
            return self.batches.skip(write, batch_id)

    def discard(self) -> int:
        """Drop every unsubmitted **Batch**, as a **Pool reset** does."""
        with storage.write(self.connection) as write:
            return batches.discard_live(write)

    def logged(self) -> list[Judgement]:
        """Every **Judgement** in the **Evidence log**, in order."""
        return evidence_log.judgements(self.connection)

    def drafted_rows(self) -> int:
        return int(self.connection.execute("SELECT COUNT(*) FROM draft_batch").fetchone()[0])

    def previewed_rows(self) -> int:
        return int(self.connection.execute("SELECT COUNT(*) FROM draft_preview").fetchone()[0])

    def empty_the_pool(self) -> None:
        with storage.write(self.connection) as write:
            pool.clear(write)


@contextmanager
def batches_rig(
    database: str | Path = ":memory:", similarities: dict[tuple[str, str], float] | None = None
) -> Generator[BatchesRig]:
    """A `BatchesRig` over a migrated `database`, nothing in the **Pool**. A file path is how a restart is
    tested: a second rig over the same file is a second connection."""
    with closing(storage.connect(database)) as connection:
        storage.migrate(connection)
        yield BatchesRig(connection, FakeSimilarities(similarities), FakeClock(FIXED_NOW))


@dataclass
class LineupRig(BatchesRig):
    """`Lineups` beside the `Batches` it draws with, over the same database and fakes: the **Line-up** is
    drawn from `Batches.ranked` with the **Embeddings** and its own **Wear**, so a **Batch** can be live
    beside it. `next` is still the **Batch**; `lineup` is the **Line-up**."""

    lineups_minted: list[str] = field(default_factory=list[str])

    def __post_init__(self) -> None:
        super().__post_init__()
        ids = count(1)

        def new_id() -> str:
            self.lineups_minted.append(f"lineup-{next(ids)}")
            return self.lineups_minted[-1]

        self.lineups = Lineups(
            self.batches.ranked,
            self.embeddings,
            lambda: self.status,
            self.clock,
            SeededRandom(2),
            new_id=new_id,
        )

    def lineup(self, *, keeping: Champion | None = None) -> Lineup:
        """The live **Line-up**, minted if there is none, as an answer is followed by the next: after a
        **Gauntlet**, `keeping` its champion."""
        shown = self.lineups.next(self.connection, keeping=keeping)
        assert isinstance(shown, Lineup), shown
        return shown

    def fresh_lineup(self) -> Lineup:
        """A new **Line-up** replacing the live one, as `/compare/lineup` serves a visit."""
        shown = self.lineups.fresh(self.connection)
        assert isinstance(shown, Lineup), shown
        return shown

    def pick(
        self, lineup_id: str, winner: str | None, *, theme: Theme | None = None
    ) -> Picked | LineupRefused:
        """Answer the **Line-up** with `winner`, or "none of these" with `None`, in its own write."""
        with storage.write(self.connection) as write:
            return self.lineups.pick(write, lineup_id, winner, theme=theme)

    def gauntlet(
        self, lineup_id: str, winner: str | None, *, theme: Theme | None = None
    ) -> Gauntleted | LineupRefused:
        """Answer the **Line-up** as a **Gauntlet** with `winner`, or "none of these" with `None`, in its own
        write."""
        with storage.write(self.connection) as write:
            return self.lineups.gauntlet(write, lineup_id, winner, theme=theme)

    def star(self, lineup_id: str, wallpaper_id: str, *, starred: bool = True) -> Lineup | LineupRefused:
        """Star one tile of the **Line-up**, or take its star off with `starred=False`, in its own write."""
        with storage.write(self.connection) as write:
            return lineup.star(write, lineup_id, wallpaper_id, starred=starred)

    def starred_rows(self) -> int:
        return int(self.connection.execute("SELECT COUNT(*) FROM lineup_stars").fetchone()[0])

    def rank(
        self, lineup_id: str, wallpaper_id: str, *, ranked: bool = True, theme: Theme | None = None
    ) -> Lineup | Ordered | LineupRefused:
        """Rank one tile next on the **Order**, or take it back with `ranked=False`, in its own write."""
        with storage.write(self.connection) as write:
            return self.lineups.rank(write, lineup_id, wallpaper_id, ranked=ranked, theme=theme)

    def order(self, lineup_id: str, *, theme: Theme | None = None) -> Ordered | LineupRefused:
        """Submit the **Order** held against the **Line-up** as it stands, in its own write."""
        with storage.write(self.connection) as write:
            return self.lineups.order(write, lineup_id, theme=theme)

    def ranked_rows(self) -> int:
        return int(self.connection.execute("SELECT COUNT(*) FROM lineup_ranks").fetchone()[0])

    def discard_lineup(self) -> int:
        """Drop the live **Line-up**, as a **Pool reset** does."""
        with storage.write(self.connection) as write:
            return lineup.discard_live(write)


@contextmanager
def lineup_rig() -> Generator[LineupRig]:
    """A `LineupRig` over a migrated in-memory database, nothing in the **Pool**."""
    with closing(storage.connect(":memory:")) as connection:
        storage.migrate(connection)
        yield LineupRig(connection, FakeSimilarities(None), FakeClock(FIXED_NOW))


def decide(connection: sqlite3.Connection, clock: Clock, verdict: Verdict, *wallpaper_ids: str) -> None:
    """Give each a **Verdict** from **History**, one **Judgement** each, as `evidence_log.edit` records it."""
    with storage.write(connection) as write:
        for wallpaper_id in wallpaper_ids:
            assert isinstance(evidence_log.edit(write, wallpaper_id, verdict, clock=clock), HistoryEntry)


def record_legacy_clearance(write: sqlite3.Connection, wallpaper_id: str, at: dt.datetime) -> None:
    """A converted **Clearance**, as migration 12 makes one of a **Decision log** that held it. Nothing
    records one any more; this appends what the conversion would have."""
    evidence_log.append(
        write,
        Judgement(
            instrument=VERDICT_GRID_V0,
            screen=evidence_log.SCREEN_HISTORY,
            shown=(Shown(evidence_log.item_key(wallpaper_id), LegacyTileResponse(LegacyEntry.CLEARED)),),
            recorded_at=evidence_log.recorded_time(write, [wallpaper_id], at),
            app=evidence_log.APP,
            app_version=evidence_log.APP_VERSION,
        ),
    )


_DECIDED_WALLPAPERS = """
SELECT w.*
FROM wallpapers AS w
WHERE 'wallhaven:' || w.id IN (
    SELECT i.item
    FROM judgement_items AS i
    JOIN judgements AS j ON j.id = i.judgement_id
    WHERE (j.instrument, j.instrument_version) = (?, ?)
        OR ((j.instrument, j.instrument_version) = (?, ?) AND j.submitted = 1)
        OR ((j.instrument, j.instrument_version) IN (VALUES (?, ?), (?, ?), (?, ?)) AND i.favourite = 1)
)
ORDER BY w.id
"""
"""Every tile of a converted grid, every tile of a submitted grid and a starred **Line-up** tile: written
apart from `evidence_log`'s spelling, matching whole keys where it takes a substring."""


def decided_wallpapers(connection: sqlite3.Connection) -> list[Wallpaper]:
    """Every **Wallpaper** ever given a **Verdict** or a **Favourite**, in or out of the **Pool**, by id.

    The oracle a test checks `evidence_log` against, so it reads the log in its own SQL and never through
    `evidence_log`: a **Skip** decides nothing, nor a **Line-up** tile left unstarred, and a legacy
    **Clearance** counts. The **Instruments** are taste's, bound as parameters.
    """
    instruments = (VERDICT_GRID_V0, VERDICT_GRID_V1, PICK_V1, ORDER_V1, GAUNTLET_V1)
    parameters = [value for each in instruments for value in (each.name, each.version)]
    return [pool.wallpaper_from_row(row) for row in connection.execute(_DECIDED_WALLPAPERS, parameters)]


@contextmanager
def raw_connection(db_path: Path) -> Generator[sqlite3.Connection]:
    connection = storage.connect(db_path)
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def tracing(connection: sqlite3.Connection, holding: str, each: Callable[[str], None]) -> Generator[None]:
    """Call `each` with every statement `connection` begins whose SQL holds `holding`, until the block ends,
    raise or not. `sqlite3` swallows what `each` raises, so a caller that must see it keeps it."""

    def hook(statement: str) -> None:
        if holding in statement:
            each(statement)

    connection.set_trace_callback(hook)
    try:
        yield
    finally:
        connection.set_trace_callback(None)


@contextmanager
def committing_as(
    reader: sqlite3.Connection, begins: str, commit: Callable[[], None], *, nth: int = 1
) -> Generator[None]:
    """Run `commit`, a write on another connection to the same file, as `reader` begins the `nth` statement
    whose SQL holds `begins`: the moment a second tab's answer lands between two of its reads.

    SQLite traces a statement as it starts, before it takes its snapshot, so the statement sees the commit
    unless an open read transaction has already taken one. `sqlite3` swallows a trace hook's exceptions, so
    they are kept and raised here, and a hook that never fired fails the test.
    """
    seen: list[str] = []
    failed: list[BaseException] = []

    def hook(statement: str) -> None:
        seen.append(statement)
        if len(seen) != nth:
            return
        try:
            commit()
        except BaseException as error:
            failed.append(error)

    with tracing(reader, begins, hook):
        yield
    if failed:
        raise failed[0]
    assert len(seen) >= nth, f"{len(seen)} statements holding {begins!r} began, not {nth}"


def write_old_pool(db_path: Path, wallpapers: Sequence[Wallpaper]) -> None:
    """Put each in `wallpapers` and the **Pool**, as an older database whose migrations stopped early holds
    them."""
    with raw_connection(db_path) as connection, storage.write(connection) as write:
        for w in wallpapers:
            write.execute(
                "INSERT INTO wallpapers (id, width, height, ratio, category, purity, favourites, colours, "
                "thumbnail_url, full_url, page_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    w.id,
                    w.width,
                    w.height,
                    w.ratio,
                    w.category,
                    w.purity,
                    w.favourites,
                    ",".join(w.colours),
                    w.thumbnail_url,
                    w.full_url,
                    w.page_url,
                ),
            )
            write.execute(
                "INSERT INTO pool (wallpaper_id, fetched_at, source) VALUES (?, ?, 'random')",
                (w.id, FIXED_NOW.isoformat()),
            )


def write_log_entries(db_path: Path, entries: Mapping[str, str]) -> None:
    """Append one **History**-style **Decision log** entry per **Wallpaper**, in the old table's words
    (`cleared` among them), behind the seam: for a database migration 12 has not yet converted."""
    with raw_connection(db_path) as connection:
        connection.executemany(
            "INSERT INTO decision_log (wallpaper_id, batch_id, verdict, recorded_at) VALUES (?, NULL, ?, ?)",
            [(w, entry, FIXED_NOW.isoformat()) for w, entry in entries.items()],
        )
