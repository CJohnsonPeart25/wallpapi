"""The **Pool** and its **Refill**, through `pool` alone: a real in-memory database, the fake Wallhaven client
and the fake clock. No `compose` and no thread, so the whole 45-calls-a-minute budget is exercised in no
real time. Searches are asserted against the fake's record because the client is an injected seam and
"searched with these parameters" has no other observable.

**Favourites** are recorded in the **Evidence log** directly and the **Filters** changed through `settings`,
as their callers do; a **Batch** retiring what it showed is `test_batches.py`'s. The last two sections use
`make_harness` because their subjects are workflows: that the settings save prunes the **Pool** at all, and
the **Pool reset**'s one transaction with its eviction tail.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
import threading
from collections.abc import Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from tests.conftest import FIXED_NOW, decide, judge, live, make_harness, record_legacy_clearance, submit_with
from tests.fakes import FakeClock, FakeSimilarities, FakeWallhavenClient, catalogue_of, wallpaper
from wallpapi import evidence_log, pool, settings, storage, workflows
from wallpapi.batches import SubmissionRefused
from wallpapi.lineup import Lineup, LineupRefused
from wallpapi.model import Verdict, Wallpaper
from wallpapi.pool import (
    CALLS_PER_MINUTE,
    ERROR_BACKOFF_SECONDS,
    IDLE_RECHECK_SECONDS,
    JOIN_TIMEOUT,
    LIKE_PAGES_PER_SUBJECT,
    WINDOW_SECONDS,
    Refill,
    RefillStatus,
    RefillStrategy,
    similar_groups,
    wait_needed,
)
from wallpapi.settings import DEFAULT_ALLOWED_RATIOS
from wallpapi.similarity import Similarity
from wallpapi.taste.judgement import Judgement, Shown
from wallpapi.taste.rng import SeededRandom
from wallpapi.taste.shape import Shape
from wallpapi.taste.verdict_grid import VERDICT_GRID_V1, GridResponse, TileResponse


@dataclass
class Rig:
    """One Refill over one database, with the fakes behind it."""

    connection: sqlite3.Connection
    refill: Refill
    wallhaven: FakeWallhavenClient
    clock: FakeClock

    def step(self, steps: int = 1) -> None:
        for _ in range(steps):
            self.refill.step()

    def configure(self, **fields: object) -> None:
        """Change the settings and prune the **Pool** in one transaction, as the settings page does."""
        with storage.write(self.connection) as write:
            updated = settings.update(write, **fields)
            assert isinstance(updated, settings.Settings), updated
            pool.prune(write, updated)

    def decide(self, verdict: Verdict, *wallpaper_ids: str) -> None:
        decide(self.connection, self.clock, verdict, *wallpaper_ids)

    def favourite(self, *wallpaper_ids: str) -> None:
        self.decide(Verdict.FAVOURITE, *wallpaper_ids)

    def members(self) -> list[str]:
        return [w.id for w in pool.members(self.connection)]

    def queries(self) -> list[object]:
        """The `q` of every search made so far: `None` for a random one."""
        return [search["query"] for search in self.wallhaven.searches]

    def like_searches(self) -> list[tuple[object, object]]:
        """The `(q, page)` of every like: search, in order."""
        return [(s["query"], s["page"]) for s in self.wallhaven.searches if s["query"] is not None]


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    with closing(storage.connect(":memory:")) as connection:
        storage.migrate(connection)
        yield connection


def rig_over(
    connection: sqlite3.Connection,
    *,
    catalogue: Sequence[Wallpaper] | None = None,
    target: int | None = 1000,
    steps: int = 0,
    similarities: Similarity | None = None,
    **client: object,
) -> Rig:
    """A Rig whose refill would keep going unless `target` says otherwise: 1000 is far above any catalogue.

    Unless told otherwise, no two subjects are alike, so each is a group of its own."""
    wallhaven = FakeWallhavenClient(catalogue_of(24) if catalogue is None else catalogue, **client)  # pyright: ignore[reportArgumentType]
    clock = FakeClock(FIXED_NOW)
    alike = FakeSimilarities() if similarities is None else similarities
    refill = Refill(lambda: connection, wallhaven, alike, clock, SeededRandom(1))
    rig = Rig(connection, refill, wallhaven, clock)
    if target is not None:
        rig.configure(pool_target_size=target)
    rig.step(steps)
    return rig


@pytest.fixture
def rig(connection: sqlite3.Connection) -> Rig:
    return rig_over(connection, steps=1)


# -- what enters the Pool ----------------------------------------------------------------------------


def test_the_refill_searches_with_every_filter_and_the_fixed_masks(rig: Rig) -> None:
    """Purity SFW and every category on. No minimum **Favourites**, which Wallhaven has no parameter for,
    and no `q`, which only the like: strategy fills in."""
    assert rig.wallhaven.searches[0] == {
        "sorting": "random",
        "purity": "100",
        "categories": "111",
        "query": None,
        "page": 1,
        "seed": None,
        "atleast": "2560x1440",
        "ratios": "16x9,16x10,21x9",
    }


def test_the_search_follows_a_shape_when_it_changes(rig: Rig) -> None:
    rig.configure(shapes=(Shape(ratios=("21x9",), min_width=1920, min_height=1080),))

    rig.step()

    latest = rig.wallhaven.searches[-1]
    assert latest["atleast"] == "1920x1080"
    assert latest["ratios"] == "21x9"


@pytest.mark.parametrize(
    ("catalogue", "admitted"),
    [
        pytest.param(
            (
                wallpaper("toosmall", width=1280, height=720),
                wallpaper("shortside", width=3840, height=1000),
                wallpaper("bigenough"),
            ),
            "bigenough",
            id="below the minimum resolution",
        ),
        # 4:3 at 2800x2100 passes the resolution Filter and fails the shape one. 3440x1440 is 2.39, not
        # 21x9's 2.33, and Wallhaven serves it under 21x9, so the local check must admit it.
        pytest.param(
            (
                wallpaper("fourbythree", width=2800, height=2100),
                wallpaper("ultrawide", width=3440, height=1440),
            ),
            "ultrawide",
            id="the wrong shape",
        ),
        pytest.param(
            (wallpaper("unloved", favourites=0), wallpaper("popular", favourites=10)),
            "popular",
            id="below the minimum favourites",
        ),
        pytest.param(
            (
                replace(wallpaper("sketchy"), purity="sketchy"),
                replace(wallpaper("explicit"), purity="nsfw"),
                wallpaper("wholesome"),
            ),
            "wholesome",
            id="not sfw",
        ),
    ],
)
def test_a_wallpaper_failing_a_filter_never_enters_the_pool(
    connection: sqlite3.Connection, catalogue: tuple[Wallpaper, ...], admitted: str
) -> None:
    """Checked locally even where the query asked for it: the API is trusted but not relied upon."""
    rig = rig_over(connection, catalogue=catalogue, steps=1)

    assert rig.members() == [admitted]


LANDSCAPE = Shape(ratios=("16x9",), min_width=2560, min_height=1440)
PORTRAIT = Shape(ratios=("9x16",), min_width=1080, min_height=1920)
FULL_HD = Shape(ratios=("16x9",), min_width=1920, min_height=1080)
WIDE_SEARCH = ("2560x1440", "16x9")
TALL_SEARCH = ("1080x1920", "9x16")
"""The `(atleast, ratios)` a random walk sends for `LANDSCAPE` and for `PORTRAIT`."""


def tall_catalogue_of(count: int) -> tuple[Wallpaper, ...]:
    """`count` distinct portrait **Wallpapers**, 2160x3840."""
    return tuple(wallpaper(f"tall{n:04d}", width=2160, height=3840) for n in range(count))


def test_a_wallpaper_satisfying_any_one_shape_enters_the_pool(connection: sqlite3.Connection) -> None:
    """The portrait is below the landscape **Shape**'s minimum on both axes and above its own, and the
    square satisfies neither."""
    rig = rig_over(
        connection,
        catalogue=(
            wallpaper("wide"),
            wallpaper("tall", width=1440, height=2560),
            wallpaper("square", width=2560, height=2560),
        ),
    )
    rig.configure(shapes=(LANDSCAPE, PORTRAIT))

    rig.step()

    assert rig.members() == ["wide", "tall"]


def test_the_stock_counts_each_member_once_for_the_first_shape_it_satisfies(
    connection: sqlite3.Connection,
) -> None:
    """`wide` satisfies `LANDSCAPE` and `FULL_HD` both, so list order decides where it counts, and the
    counts always sum to the **Pool**."""
    rig = rig_over(
        connection,
        catalogue=(
            wallpaper("wide"),
            wallpaper("small", width=1920, height=1080),
            wallpaper("tall", width=2160, height=3840),
        ),
    )
    rig.configure(shapes=(LANDSCAPE, PORTRAIT, FULL_HD))
    rig.step()

    assert pool.stock(connection, (LANDSCAPE, PORTRAIT, FULL_HD)) == (1, 1, 1)
    assert pool.stock(connection, (FULL_HD, LANDSCAPE, PORTRAIT)) == (2, 0, 1)


def test_the_same_wallpaper_met_twice_joins_the_pool_once(connection: sqlite3.Connection) -> None:
    repeated = tuple(wallpaper(f"dup{n:02d}") for n in range(10) for _ in range(3))

    rig = rig_over(connection, catalogue=repeated, page_size=30, steps=1)

    assert rig.members() == [f"dup{n:02d}" for n in range(10)]


def test_a_decided_wallpaper_met_again_is_not_admitted(connection: sqlite3.Connection) -> None:
    """ADR 0016: decided once. Any decision at all refuses it, a legacy **Clearance** included, because that
    resolves to nothing yet was a decision; the `wallpapers` row is still refreshed."""
    rig = rig_over(connection, catalogue=catalogue_of(4), target=None)
    with storage.write(connection) as write:
        write.executemany(
            "INSERT INTO wallpapers (id, width, height, ratio, category, purity, favourites, colours, "
            "thumbnail_url, full_url, page_url) VALUES (?, 1, 1, '', '', 'sfw', 0, '', '', '', '')",
            [("wp0000",), ("wp0001",)],
        )
    rig.decide(Verdict.IGNORE, "wp0000")
    with storage.write(connection) as write:
        record_legacy_clearance(write, "wp0001", FIXED_NOW)

    rig.step()

    assert rig.members() == ["wp0002", "wp0003"]
    refreshed = connection.execute("SELECT width FROM wallpapers WHERE id = 'wp0000'").fetchone()
    assert refreshed["width"] == 3840


def test_a_wallpaper_only_ever_shown_without_a_verdict_or_favourite_is_admitted(
    connection: sqlite3.Connection,
) -> None:
    """ADR 0027: being shown is not deciding. A **Skip** records its tiles and decides none of them, a mark
    drafted on it included; an unmarked tile on a submitted **Batch** is an **Ignore**, and is refused."""
    rig = rig_over(connection, catalogue=catalogue_of(3), target=None)
    with storage.write(connection) as write:
        write.executemany(
            "INSERT INTO wallpapers (id, width, height, ratio, category, purity, favourites, colours, "
            "thumbnail_url, full_url, page_url) VALUES (?, 1, 1, '', '', 'sfw', 0, '', '', '', '')",
            [("wp0000",), ("wp0001",), ("wp0002",)],
        )
        for tiles, submitted in [
            ((("wp0000", TileResponse()), ("wp0001", TileResponse(favourite=True))), False),
            ((("wp0002", TileResponse()),), True),
        ]:
            evidence_log.append(
                write,
                Judgement(
                    instrument=VERDICT_GRID_V1,
                    screen="batch",
                    shown=tuple(Shown(evidence_log.item_key(w), response) for w, response in tiles),
                    recorded_at=FIXED_NOW,
                    app="wallpapi",
                    app_version="0.1.0",
                    response=GridResponse(submitted=submitted),
                ),
            )

    rig.step()

    assert rig.members() == ["wp0000", "wp0001"]


def test_admission_stamps_the_first_arrival_as_utc_from_the_clock(connection: sqlite3.Connection) -> None:
    """Invariant 5: `fetched_at` is an ISO 8601 UTC string from the injected clock, never the machine's, and a
    **Wallpaper** met again keeps the time it first arrived."""
    rig = rig_over(connection, catalogue=catalogue_of(1), steps=1)
    rig.clock.advance(3600)
    rig.step()

    (stored,) = [row["fetched_at"] for row in connection.execute("SELECT fetched_at FROM pool")]

    assert stored == FIXED_NOW.isoformat()
    assert dt.datetime.fromisoformat(stored).tzinfo == dt.UTC


def test_changing_the_filters_prunes_the_members_that_no_longer_pass(connection: sqlite3.Connection) -> None:
    """A **Verdict** does not exempt a member from a **Filter**, and only the **Pool** row goes: the
    **Decision log** keeps its entry."""
    rig = rig_over(
        connection,
        catalogue=(
            wallpaper("modest", width=2560, height=1440),
            wallpaper("judged", width=2560, height=1440),
            wallpaper("huge", width=3840, height=2160),
        ),
        steps=1,
    )
    rig.decide(Verdict.LIKE, "judged")

    rig.configure(shapes=(Shape(ratios=DEFAULT_ALLOWED_RATIOS, min_width=3840, min_height=2160),))

    assert rig.members() == ["huge"]
    assert evidence_log.resolve(connection, ["judged"])["judged"].verdict is Verdict.LIKE


def test_retiring_drops_only_the_named_members_and_keeps_their_rows(connection: sqlite3.Connection) -> None:
    """What a submitted **Batch** showed leaves the **Pool** (ADR 0016); the `wallpapers` row stays, since
    **History** and the **Library** still show it, and a name not in the **Pool** is no error."""
    rig = rig_over(connection, catalogue=catalogue_of(4), steps=1)

    with storage.write(connection) as write:
        pool.retire(write, ["wp0001", "wp0003", "never-admitted"])

    assert rig.members() == ["wp0000", "wp0002"]
    assert connection.execute("SELECT COUNT(*) FROM wallpapers").fetchone()[0] == 4


def test_a_member_is_contained_until_it_is_retired(connection: sqlite3.Connection) -> None:
    """The thumbnail downloader's recheck before each fetch; a `wallpapers` row alone is not membership."""
    rig_over(connection, catalogue=catalogue_of(2), steps=1)

    with storage.write(connection) as write:
        pool.retire(write, ["wp0001"])

    assert pool.contains(connection, "wp0000")
    assert not pool.contains(connection, "wp0001")
    assert not pool.contains(connection, "never-admitted")


def test_clearing_empties_the_pool_and_keeps_every_row_and_entry(connection: sqlite3.Connection) -> None:
    """A **Pool reset**'s half in `pool`: membership only, so the `wallpapers` rows and the **Evidence log**
    carry over and every **Score** with them."""
    rig = rig_over(connection, catalogue=catalogue_of(3), steps=1)
    rig.decide(Verdict.LIKE, "wp0001")

    with storage.write(connection) as write:
        cleared = pool.clear(write)

    assert cleared == 3
    assert rig.members() == []
    assert connection.execute("SELECT COUNT(*) FROM wallpapers").fetchone()[0] == 3
    assert evidence_log.resolve(connection, ["wp0001"])["wp0001"].verdict is Verdict.LIKE


def test_any_recorded_wallpaper_is_looked_up_member_or_not(connection: sqlite3.Connection) -> None:
    """**History** shows what the **Pool** retired: the `wallpapers` row is the record, not membership."""
    rig_over(connection, catalogue=catalogue_of(3), steps=1)

    with storage.write(connection) as write:
        pool.retire(write, ["wp0001"])

    assert pool.wallpapers(connection, ["wp0001", "wp0002", "never-admitted"]) == {
        w.id: w for w in catalogue_of(3)[1:]
    }
    assert pool.wallpapers(connection, []) == {}


def test_more_wallpapers_than_sqlite_binds_in_one_statement_are_all_looked_up(
    connection: sqlite3.Connection,
) -> None:
    """The refill looks up every **Lookalike** subject at once, every **Favourite** and **Like** ever
    recorded. SQLite's limit is lowered here below the ids asked about, so they span several statements."""
    catalogue = catalogue_of(10)
    rig_over(connection, catalogue=catalogue, steps=1)
    with storage.write(connection) as write:
        pool.retire(write, ["wp0003"])
    connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 3)

    found = pool.wallpapers(connection, [*(w.id for w in catalogue), "never-admitted"])

    assert found == {w.id: w for w in catalogue}


def test_a_settings_change_that_touches_no_filter_prunes_nothing(rig: Rig) -> None:
    before = rig.members()

    rig.configure(batch_size=4, library_path=Path.home() / "elsewhere")

    assert rig.members() == before


def test_lowering_the_target_below_the_pool_trims_nothing(rig: Rig) -> None:
    """A **Pool** above its target drains by submission rather than being cut."""
    assert len(rig.members()) == 24

    rig.configure(pool_target_size=5)

    status = rig.refill.status()
    assert status.pool_size == 24
    assert status.at_target
    assert rig.refill.wait() == IDLE_RECHECK_SECONDS


# -- when the refill runs ----------------------------------------------------------------------------


def test_the_refill_fills_the_pool_up_to_the_target_then_idles(connection: sqlite3.Connection) -> None:
    """Four a page and a target of ten: three calls, and the **Pool** overshoots to the page boundary. At
    target it waits long and cancellably, rather than spinning on a count."""
    rig = rig_over(connection, catalogue=catalogue_of(40), page_size=4, target=10)

    rig.step(4)

    assert len(rig.wallhaven.searches) == 3
    assert rig.refill.status().pool_size == 12
    assert rig.refill.status().at_target
    assert rig.refill.wait() == IDLE_RECHECK_SECONDS


def test_the_refill_runs_again_once_the_pool_drops_below_target(connection: sqlite3.Connection) -> None:
    rig = rig_over(connection, catalogue=catalogue_of(24), page_size=4, target=8, steps=3)
    assert rig.refill.wait() == IDLE_RECHECK_SECONDS

    rig.configure(pool_target_size=20)

    assert rig.refill.wait() == 0.0
    calls_before = len(rig.wallhaven.searches)
    rig.step()
    assert len(rig.wallhaven.searches) == calls_before + 1


def test_retiring_takes_a_pool_at_target_below_it_and_wakes_the_refill(
    connection: sqlite3.Connection,
) -> None:
    """The bug ADR 0016 was written for: at target nothing ever left the **Pool**, so the refill idled
    for good. A submission retires what it showed (`test_batches.py`); this is the refill seeing it."""
    rig = rig_over(connection, target=24, steps=1)
    assert rig.refill.wait() == IDLE_RECHECK_SECONDS

    with storage.write(connection) as write:
        pool.retire(write, rig.members()[:8])

    assert not rig.refill.status().at_target
    assert rig.refill.wait() != IDLE_RECHECK_SECONDS


def test_the_status_reports_the_pool_against_its_target_and_whether_the_loop_is_running(rig: Rig) -> None:
    status = rig.refill.status()

    assert status == RefillStatus(
        pool_size=24,
        target_size=1000,
        running=False,
        last_run_at=FIXED_NOW,
        last_error=None,
        last_error_at=None,
        last_strategy=RefillStrategy.RANDOM,
        by_strategy={RefillStrategy.RANDOM: 24, RefillStrategy.LIKE: 0},
    )
    assert not status.at_target
    with rig.refill.running():
        assert rig.refill.status().running
    assert not rig.refill.status().running


@pytest.mark.parametrize(
    ("catalogue_size", "walk"),
    [
        pytest.param(40, [(1, None), (2, "seed-1"), (3, "seed-1")], id="carried across one walk"),
        pytest.param(4, [(1, None), (2, "seed-1")], id="an empty page ends it and spends the shape"),
    ],
)
def test_the_seed_is_carried_across_the_pages_of_one_walk_and_no_further(
    connection: sqlite3.Connection, catalogue_size: int, walk: list[tuple[int, str | None]]
) -> None:
    """Without the seed Wallhaven reshuffles on every page; reused across walks, it returns the same
    **Wallpapers**. An empty page, not `meta.last_page`, is the end of a walk, and with the **Shape** below
    its share it has seen every **Wallpaper** of that **Shape**: the third step searches nothing."""
    rig = rig_over(connection, catalogue=catalogue_of(catalogue_size), page_size=4, seed="seed-1")

    rig.step(3)

    assert [(s["page"], s["seed"]) for s in rig.wallhaven.searches] == walk


def test_reaching_the_target_ends_the_walk(connection: sqlite3.Connection) -> None:
    """Idling and then resuming is a new walk, on a new seed."""
    rig = rig_over(connection, catalogue=catalogue_of(40), page_size=4, seed="seed-1", target=6, steps=3)

    rig.configure(pool_target_size=1000)
    rig.step()

    assert rig.wallhaven.searches[-1]["page"] == 1
    assert rig.wallhaven.searches[-1]["seed"] is None


# -- one walk per Shape ------------------------------------------------------------------------------


def two_shapes(
    connection: sqlite3.Connection,
    *,
    target: int,
    wide: int = 40,
    tall: int = 40,
    like_results: dict[str, tuple[Wallpaper, ...]] | None = None,
) -> Rig:
    """`LANDSCAPE` then `PORTRAIT`, four a page, each answered from a catalogue of its own."""
    rig = rig_over(
        connection,
        catalogues={WIDE_SEARCH: catalogue_of(wide, prefix="wide"), TALL_SEARCH: tall_catalogue_of(tall)},
        page_size=4,
        target=target,
        like_results=like_results,
    )
    rig.configure(shapes=(LANDSCAPE, PORTRAIT))
    return rig


def walked_shapes(rig: Rig) -> list[tuple[object, object, object]]:
    """The `(atleast, ratios, page)` of every search, in order."""
    return [(s["atleast"], s["ratios"], s["page"]) for s in rig.wallhaven.searches]


def test_the_refill_walks_each_shape_in_turn_with_its_own_search_to_an_even_split(
    connection: sqlite3.Connection,
) -> None:
    """A target of 16 is a share of 8 each. Each **Shape** pages on through its own walk, in list order."""
    rig = two_shapes(connection, target=16)

    rig.step(6)

    assert walked_shapes(rig) == [(*WIDE_SEARCH, 1), (*TALL_SEARCH, 1), (*WIDE_SEARCH, 2), (*TALL_SEARCH, 2)]
    assert pool.stock(connection, (LANDSCAPE, PORTRAIT)) == (8, 8)
    assert rig.refill.wait() == IDLE_RECHECK_SECONDS


def test_an_odd_target_gives_its_remainder_to_the_first_shape_so_the_pool_reaches_it(
    connection: sqlite3.Connection,
) -> None:
    """A target of 17 is shares of 9 and 8, one wallpaper a page: shares of 8 and 8 would leave nothing
    walkable one short of the target, and the refill idling below it for good."""
    rig = rig_over(
        connection,
        catalogues={WIDE_SEARCH: catalogue_of(40, prefix="wide"), TALL_SEARCH: tall_catalogue_of(40)},
        page_size=1,
        target=17,
    )
    rig.configure(shapes=(LANDSCAPE, PORTRAIT))

    rig.step(30)

    assert pool.stock(connection, (LANDSCAPE, PORTRAIT)) == (9, 8)
    assert len(pool.members(connection)) == 17


def test_a_shape_at_its_share_gives_its_turns_to_the_others(connection: sqlite3.Connection) -> None:
    """Twelve landscapes from before the portrait **Shape** was added, and a target of 20: the landscape
    share of 10 is met, so every turn is the portrait's until the **Pool** is at target, and the target caps
    the whole: the portrait rests below its share."""
    rig = rig_over(connection, catalogues={WIDE_SEARCH: catalogue_of(40)}, page_size=4, target=20)
    rig.configure(shapes=(LANDSCAPE,))
    rig.step(3)
    rig.wallhaven.catalogues[TALL_SEARCH] = list(tall_catalogue_of(40))
    rig.configure(shapes=(LANDSCAPE, PORTRAIT))

    rig.step(3)

    assert walked_shapes(rig)[3:] == [(*TALL_SEARCH, 1), (*TALL_SEARCH, 2)]
    assert pool.stock(connection, (LANDSCAPE, PORTRAIT)) == (12, 8)


@pytest.mark.parametrize(
    ("change", "next_page"),
    [
        pytest.param({"batch_size": 4}, (3, "seed-1"), id="any other setting keeps the walk's place"),
        pytest.param({"shapes": (LANDSCAPE,)}, (1, None), id="an edited shape starts afresh"),
    ],
)
def test_an_edited_shape_starts_a_fresh_walk(
    connection: sqlite3.Connection, change: dict[str, object], next_page: tuple[int, str | None]
) -> None:
    """A seed belongs to one query: carried into an edited **Shape**'s it would page through a shuffle it
    never started."""
    rig = rig_over(connection, catalogue=catalogue_of(40), page_size=4, seed="seed-1", steps=2)

    rig.configure(**change)
    rig.step()

    assert (rig.wallhaven.searches[-1]["page"], rig.wallhaven.searches[-1]["seed"]) == next_page


def test_a_spent_shape_is_searched_no_more_and_the_pool_comes_to_rest(connection: sqlite3.Connection) -> None:
    """Four portraits in all: the portrait walk's second page is empty, so that **Shape** is spent. The
    landscape share of 8 is met, so nothing is walkable and the **Pool** rests below its target of 16
    rather than asking Wallhaven again for what it has said is not there."""
    rig = two_shapes(connection, target=16, tall=4)

    rig.step(8)

    assert walked_shapes(rig) == [(*WIDE_SEARCH, 1), (*TALL_SEARCH, 1), (*WIDE_SEARCH, 2), (*TALL_SEARCH, 2)]
    assert pool.stock(connection, (LANDSCAPE, PORTRAIT)) == (8, 4)
    assert rig.refill.wait() == IDLE_RECHECK_SECONDS


def test_starting_afresh_mid_search_outlasts_the_page_that_spends_the_shape(tmp_path: Path) -> None:
    """A **Pool reset** on a request thread while the refill thread waits on the empty page that spends its
    **Shape**: the reset is the later word, so the next step walks that **Shape** again from a fresh seed."""
    connections = storage.ThreadConnections(tmp_path / "wallpapi.db")
    storage.migrate(connections.get())
    wallhaven = FakeWallhavenClient(catalogue_of(4), page_size=4, seed="seed-1")
    refill = Refill(connections.get, wallhaven, FakeSimilarities(), FakeClock(FIXED_NOW), SeededRandom(1))
    refill.step()
    release = threading.Event()
    wallhaven.searched.clear()
    wallhaven.hold_searches = release
    stepping = threading.Thread(target=refill.step)

    stepping.start()
    try:
        assert wallhaven.searched.wait(JOIN_TIMEOUT), "the step should be inside its search"
        refill.start_afresh()
    finally:
        release.set()
        stepping.join(JOIN_TIMEOUT)
    refill.step()

    assert [(s["page"], s["seed"]) for s in wallhaven.searches] == [(1, None), (2, "seed-1"), (1, None)]


def test_a_like_search_carries_every_walkable_shape(connection: sqlite3.Connection) -> None:
    """The smallest minimum on each axis and every ratio, so no walkable **Shape** loses a lookalike to the
    search; the local check sorts them. Once the portrait **Shape** is spent it is left out."""
    rig = two_shapes(connection, target=1000, tall=0, like_results={"wide0000": catalogue_of(8, prefix="lk")})
    rig.step()
    rig.favourite("wide0000")

    rig.step(3)

    assert [(s["query"], s["atleast"], s["ratios"]) for s in rig.wallhaven.searches[1:]] == [
        ("like:wide0000", "1080x1440", "16x9,9x16"),
        (None, *TALL_SEARCH),
        ("like:wide0000", *WIDE_SEARCH),
    ]


@pytest.mark.parametrize("budget", [1, settings.DEFAULT_API_CALLS_PER_MINUTE, CALLS_PER_MINUTE])
def test_the_api_budget_a_minute_and_it_frees_as_the_oldest_leave(
    connection: sqlite3.Connection, budget: int
) -> None:
    """The fake clock never moves on its own, so the whole budget lands in one instant and the next call
    waits the whole window: a limiter that slept would have made this take as many seconds. Then it waits
    only until the oldest ages out."""
    rig = rig_over(connection, catalogue=catalogue_of(400), page_size=1)
    rig.configure(api_calls_per_minute=budget)

    for _ in range(CALLS_PER_MINUTE + 5):
        if rig.refill.wait() == 0.0:
            rig.step()

    assert len(rig.wallhaven.searches) == budget
    assert rig.refill.wait() == WINDOW_SECONDS

    rig.clock.advance(WINDOW_SECONDS - 10)
    assert rig.refill.wait() == 10.0

    rig.clock.advance(10)
    assert rig.refill.wait() == 0.0
    rig.step()
    assert len(rig.wallhaven.searches) == budget + 1


def test_no_minute_ever_holds_more_calls_than_the_budget(connection: sqlite3.Connection) -> None:
    """Driven as the thread drives it, a second at a time for five minutes: whichever 60 seconds are taken,
    no more than the budget fall inside them, and the call after a full window is the one the oldest
    frees."""
    rig = rig_over(connection, catalogue=catalogue_of(400), page_size=1)
    rig.configure(api_calls_per_minute=10)
    called_at: list[float] = []

    for second in range(300):
        while rig.refill.wait() == 0.0:
            called_at.append(float(second))
            rig.step()
        rig.clock.advance(1)

    assert max(sum(start <= t < start + WINDOW_SECONDS for t in called_at) for start in called_at) == 10
    assert called_at[10] == called_at[0] + WINDOW_SECONDS


def test_lowering_the_budget_waits_until_enough_calls_age_out(connection: sqlite3.Connection) -> None:
    """Twenty calls a second apart, then a budget of ten: the eleventh oldest, made at t=10, must leave the
    window before the next call, so at t=20 that is 50 seconds away. Not a whole fresh window."""
    rig = rig_over(connection, catalogue=catalogue_of(400), page_size=1)
    for _ in range(20):
        rig.step()
        rig.clock.advance(1)

    rig.configure(api_calls_per_minute=10)

    assert rig.refill.wait() == 50.0


@pytest.mark.parametrize(
    ("budget", "remaining", "wait"),
    [
        # 45 - 35 = 10 left is what other traffic on this IP may have; at or under it, hold the minute.
        pytest.param(35, 10, WINDOW_SECONDS, id="at the share left for others"),
        pytest.param(35, 0, WINDOW_SECONDS, id="none left"),
        pytest.param(35, 11, 0.0, id="above it adds nothing"),
        pytest.param(45, 0, WINDOW_SECONDS, id="the whole 45 still holds at none left"),
        pytest.param(45, 1, 0.0, id="the whole 45 goes on while one is left"),
        pytest.param(40, 5, WINDOW_SECONDS, id="a higher budget leaves others less"),
        pytest.param(40, 6, 0.0, id="and holds only at that"),
        pytest.param(35, None, 0.0, id="no header is today's behaviour"),
    ],
)
def test_wallhavens_count_holds_the_refill_back_a_minute(
    connection: sqlite3.Connection, budget: int, remaining: int | None, wait: float
) -> None:
    """Wallhaven counts every caller on this IP, so its remaining count knows about calls this process never
    made. When it says the rest of the 45 is used, the next call waits a minute from that answer: no reset
    header exists, and asking sooner would spend a call (ADR 0020)."""
    rig = rig_over(connection, remaining=remaining)
    rig.configure(api_calls_per_minute=budget)
    rig.clock.advance(5)

    rig.step()

    assert rig.refill.wait() == wait
    rig.clock.advance(20)
    assert rig.refill.wait() == max(0.0, wait - 20)


def test_the_hold_follows_the_latest_answer(connection: sqlite3.Connection) -> None:
    """A later answer with room, or with no count at all, ends the hold: it is the fresher word."""
    rig = rig_over(connection, catalogue=catalogue_of(400), page_size=1, remaining=0)
    rig.step()
    assert rig.refill.wait() == WINDOW_SECONDS

    rig.clock.advance(WINDOW_SECONDS)
    rig.wallhaven.remaining = None
    rig.step()

    assert rig.refill.wait() == 0.0


def test_the_hold_reads_the_budget_when_it_waits(connection: sqlite3.Connection) -> None:
    """Raising the budget lowers the share left for others, so a held count can stop holding at once."""
    rig = rig_over(connection, remaining=8)
    rig.step()
    assert rig.refill.wait() == WINDOW_SECONDS

    rig.configure(api_calls_per_minute=40)

    assert rig.refill.wait() == 0.0


def test_a_failed_call_drops_wallhavens_count_and_the_back_off_decides(
    connection: sqlite3.Connection,
) -> None:
    """A 429 saying "five seconds" is fresher than a count from an earlier answer, so the hold goes and the
    back-off alone decides."""
    rig = rig_over(connection, catalogue=catalogue_of(400), page_size=1, remaining=0)
    rig.step()
    rig.wallhaven.rate_limited_calls = 2
    rig.wallhaven.retry_after = 5.0

    rig.step()

    assert rig.refill.wait() == 5.0


FULL = [0.0] * CALLS_PER_MINUTE
ALL_BUT_ONE = [0.0] * (CALLS_PER_MINUTE - 1)
ONE_A_SECOND = [float(n) for n in range(50)]


@pytest.mark.parametrize(
    ("calls", "now", "wait"),
    [
        pytest.param((), 0.0, 0.0, id="no calls yet"),
        # 45 in one instant is the worst shape the budget allows, and the 45th still must not wait: spacing
        # calls evenly would pass "never exceeds" while halving the refill's throughput.
        pytest.param(ALL_BUT_ONE, 0.0, 0.0, id="a full minute is allowed without waiting"),
        pytest.param(FULL, 0.0, WINDOW_SECONDS, id="the 46th waits for the oldest to leave"),
        pytest.param(FULL, 20.0, WINDOW_SECONDS - 20.0, id="and not a moment longer"),
        pytest.param(FULL, WINDOW_SECONDS, 0.0, id="the oldest has left"),
        pytest.param([*FULL, 100.0], 100.0, 0.0, id="a sliding window, not a bucket"),
        # At t=65 the calls at 0..4 have aged out, leaving 45; at t=64 the call at 5 must age out first.
        pytest.param(ONE_A_SECOND, 65.0, 0.0, id="spread calls drain the window"),
        pytest.param(ONE_A_SECOND, 64.0, 1.0, id="measured from the oldest still inside"),
        pytest.param(
            [*ALL_BUT_ONE[1:], 30.0, 0.0], 30.0, WINDOW_SECONDS - 30.0, id="unordered is sorted, not trusted"
        ),
    ],
)
def test_the_minute_window(calls: Sequence[float], now: float, wait: float) -> None:
    """Pure "how long must I wait" over monotonic timestamps (ADR 0005); the caller waits. Monotonic, because
    a wall clock jumping back over a daylight-saving change would hand out free calls."""
    assert wait_needed(calls, now=now) == wait


# -- when Wallhaven says no --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("retry_after", "wait"),
    [
        pytest.param(17.0, 17.0, id="Retry-After honoured"),
        pytest.param(None, ERROR_BACKOFF_SECONDS, id="default"),
    ],
)
def test_a_429_backs_off_and_the_call_after_the_back_off_succeeds(
    connection: sqlite3.Connection, retry_after: float | None, wait: float
) -> None:
    """Wallhaven knows when it will answer again; without that, "immediately" would be the worst guess.
    A transient failure must not stick: the last error is what the last call did."""
    rig = rig_over(connection, rate_limited_calls=1, retry_after=retry_after, steps=1)

    assert rig.refill.wait() == wait
    assert rig.refill.status().last_error
    rig.clock.advance(wait)

    assert rig.refill.wait() == 0.0
    rig.step()
    assert rig.refill.status().pool_size == 24
    assert rig.refill.status().last_error is None
    assert rig.refill.status().last_error_at is None


def test_a_transport_failure_is_recorded_with_when_and_never_raised(connection: sqlite3.Connection) -> None:
    """A failed **API call** never propagates out of `step`, so the thread has nothing to catch."""
    rig = rig_over(connection, fail_from_call=1)
    rig.clock.advance(5)

    rig.step()

    status = rig.refill.status()
    assert status.last_error and "set up to fail" in status.last_error
    assert status.last_error_at == FIXED_NOW + dt.timedelta(seconds=5)
    assert status.pool_size == 0
    assert rig.refill.wait() == ERROR_BACKOFF_SECONDS


def test_a_failed_call_retries_the_same_page_rather_than_skipping_it(connection: sqlite3.Connection) -> None:
    """Advancing past it would thin the walk by a page every time the network hiccuped."""
    rig = rig_over(connection, catalogue=catalogue_of(40), page_size=4, fail_from_call=2)

    rig.step(3)

    assert [s["page"] for s in rig.wallhaven.searches] == [1, 2, 2]


def test_the_status_is_one_snapshot_while_a_step_is_mid_search(tmp_path: Path) -> None:
    """Read from a request thread while the refill thread is held inside its **API call**: the lock is not
    held across the call, so `status` answers, and it answers with this step's run and strategy beside the
    last call's error and its time, never one without the other. Then the step lands and clears both."""
    connections = storage.ThreadConnections(tmp_path / "wallpapi.db")
    storage.migrate(connections.get())
    wallhaven = FakeWallhavenClient(catalogue_of(24), fail_from_call=1)
    clock = FakeClock(FIXED_NOW)
    refill = Refill(connections.get, wallhaven, FakeSimilarities(), clock, SeededRandom(1))
    refill.step()
    failed = refill.status()
    assert failed.last_error is not None
    clock.advance(ERROR_BACKOFF_SECONDS)
    wallhaven.fail_from_call = None
    wallhaven.searched.clear()
    release = threading.Event()
    wallhaven.hold_searches = release
    stepping = threading.Thread(target=refill.step)

    seen: list[RefillStatus] = []
    # Read on a third thread, so a lock held across the call fails the join rather than hanging the test.
    reading = threading.Thread(target=lambda: seen.append(refill.status()))

    stepping.start()
    try:
        assert wallhaven.searched.wait(JOIN_TIMEOUT), "the step should be inside its search"
        reading.start()
        reading.join(JOIN_TIMEOUT)
        assert not reading.is_alive(), "status waited on the step's API call"
    finally:
        release.set()
        stepping.join(JOIN_TIMEOUT)

    (during,) = seen
    assert during == replace(failed, last_run_at=FIXED_NOW + dt.timedelta(seconds=ERROR_BACKOFF_SECONDS))
    after = refill.status()
    assert (after.last_error, after.last_error_at, after.pool_size) == (None, None, 24)


# -- the like: strategy ------------------------------------------------------------------------------


def liking(
    connection: sqlite3.Connection, like_results: dict[str, tuple[Wallpaper, ...]], *, page_size: int = 24
) -> Rig:
    """Two random arrivals, `wp0000` and `wp0001`, to favourite, from a random walk that never runs dry."""
    return rig_over(
        connection,
        catalogue=catalogue_of(2),
        like_results=like_results,
        page_size=page_size,
        steps=1,
        endless=True,
    )


def test_like_searches_take_every_other_step_once_there_is_a_favourite_and_never_before(
    connection: sqlite3.Connection,
) -> None:
    """A fresh install has nothing to search like:, so taking turns before then would waste half the
    budget. After, strict alternation is what keeps either strategy from starving the other."""
    rig = liking(connection, {"wp0000": catalogue_of(8, prefix="lk")})
    rig.step(2)
    assert rig.queries() == [None, None, None]
    assert rig.refill.status().last_strategy is RefillStrategy.RANDOM

    rig.favourite("wp0000")
    rig.step(4)

    assert rig.queries()[3:] == ["like:wp0000", None, "like:wp0000", None]


def test_the_status_counts_the_pool_by_the_strategy_that_brought_each_member_in(
    connection: sqlite3.Connection,
) -> None:
    """Whether the like: search is feeding the **Pool** at all, once there are **Favourites**. A strategy
    with no members is there as a zero, not missing."""
    rig = liking(connection, {"wp0000": catalogue_of(8, prefix="lk")})
    assert rig.refill.status().by_strategy == {RefillStrategy.RANDOM: 2, RefillStrategy.LIKE: 0}

    rig.favourite("wp0000")
    rig.step()

    assert rig.refill.status().by_strategy == {RefillStrategy.RANDOM: 2, RefillStrategy.LIKE: 8}


def test_retiring_members_lowers_their_strategys_count(connection: sqlite3.Connection) -> None:
    rig = liking(connection, {"wp0000": catalogue_of(8, prefix="lk")})
    rig.favourite("wp0000")
    rig.step()

    with storage.write(connection) as write:
        pool.retire(write, ["lk0000", "lk0001", "lk0002", "wp0001"])

    assert rig.refill.status().by_strategy == {RefillStrategy.RANDOM: 1, RefillStrategy.LIKE: 5}


def test_a_member_met_again_by_the_other_strategy_keeps_its_first_source(
    connection: sqlite3.Connection,
) -> None:
    """`wp0001` arrived at random; a like: search finding it too does not make it a lookalike."""
    met_again = catalogue_of(2)[1]
    rig = liking(connection, {"wp0000": (*catalogue_of(3, prefix="lk"), met_again)})
    rig.favourite("wp0000")
    rig.step()

    assert rig.refill.status().by_strategy == {RefillStrategy.RANDOM: 2, RefillStrategy.LIKE: 3}


def test_a_like_search_carries_the_favourite_and_the_same_filters(connection: sqlite3.Connection) -> None:
    """Sorted by relevance: the point is the most similar first, which a random sort would throw away."""
    rig = liking(connection, {"wp0000": catalogue_of(8, prefix="lk")})
    rig.configure(shapes=(Shape(ratios=DEFAULT_ALLOWED_RATIOS, min_width=1920, min_height=1080),))
    rig.favourite("wp0000")

    rig.step()

    assert rig.refill.status().last_strategy is RefillStrategy.LIKE
    assert rig.wallhaven.searches[-1] == {
        "sorting": "relevance",
        "query": "like:wp0000",
        "purity": "100",
        "categories": "111",
        "page": 1,
        "seed": None,
        "atleast": "1920x1080",
        "ratios": "16x9,16x10,21x9",
    }


def test_like_results_pass_the_same_filters_into_the_pool(connection: sqlite3.Connection) -> None:
    rig = liking(
        connection, {"wp0000": (wallpaper("likeable"), wallpaper("toosmall", width=1280, height=720))}
    )
    rig.favourite("wp0000")

    rig.step()

    assert rig.like_searches() == [("like:wp0000", 1)]
    assert rig.members() == ["wp0000", "wp0001", "likeable"]


def test_a_like_result_already_in_the_pool_is_not_added_twice(connection: sqlite3.Connection) -> None:
    rig = liking(connection, {"wp0000": (wallpaper("wp0001"), wallpaper("fresh"))})
    rig.favourite("wp0000")

    rig.step()

    assert rig.like_searches() == [("like:wp0000", 1)]
    assert rig.members() == ["wp0000", "wp0001", "fresh"]


def test_a_like_walk_stops_at_an_empty_page_and_moves_to_the_next_favourite(
    connection: sqlite3.Connection,
) -> None:
    """Which **Favourite** goes first is the seeded source's business, so this pins the shape of the walk."""
    rig = liking(
        connection,
        {"wp0000": catalogue_of(2, prefix="la"), "wp0001": catalogue_of(2, prefix="lb")},
        page_size=2,
    )
    rig.favourite("wp0000", "wp0001")

    rig.step(6)

    walked = rig.like_searches()
    first = walked[0][0]
    assert walked[0] == (first, 1)
    assert walked[1] == (first, 2), "the walk pages on while the page it got was full"
    assert walked[2][0] != first, "an empty page ends the walk and the next Favourite gets a turn"
    assert walked[2][1] == 1


def test_a_like_walk_stops_at_the_page_cap_and_moves_to_the_next_favourite(
    connection: sqlite3.Connection,
) -> None:
    """The tail of a like: result set is only weakly similar: six pages available, three taken."""
    rig = liking(
        connection,
        {"wp0000": catalogue_of(12, prefix="la"), "wp0001": catalogue_of(12, prefix="lb")},
        page_size=2,
    )
    rig.favourite("wp0000", "wp0001")

    rig.step(10)

    walked = rig.like_searches()
    first = walked[0][0]
    assert [page for subject, page in walked if subject == first] == [1, 2, 3]
    assert walked[LIKE_PAGES_PER_SUBJECT][0] != first


def test_every_favourite_gets_a_turn_before_any_is_walked_twice(connection: sqlite3.Connection) -> None:
    """Empty like: results make every walk one page long, so the rotation is all that is on show."""
    rig = rig_over(
        connection,
        catalogue=catalogue_of(3),
        like_results={"wp0000": (), "wp0001": (), "wp0002": ()},
        steps=1,
        endless=True,
    )
    rig.favourite("wp0000", "wp0001", "wp0002")

    rig.step(12)

    walked = [subject for subject, _ in rig.like_searches()]
    assert set(walked[:3]) == {"like:wp0000", "like:wp0001", "like:wp0002"}
    assert set(walked[3:6]) == {"like:wp0000", "like:wp0001", "like:wp0002"}


def test_a_failed_like_search_backs_off_and_the_refill_carries_on_alternating(
    connection: sqlite3.Connection,
) -> None:
    """Recorded, backed off and never raised, and the failed page is retried as a random one is."""
    rig = liking(connection, {"wp0000": catalogue_of(8, prefix="lk")})
    rig.favourite("wp0000")

    rig.wallhaven.fail_from_call = 2
    rig.step()

    assert rig.refill.status().last_error
    assert rig.refill.status().last_strategy is RefillStrategy.LIKE
    assert rig.refill.wait() == ERROR_BACKOFF_SECONDS

    rig.wallhaven.fail_from_call = None
    rig.clock.advance(ERROR_BACKOFF_SECONDS)
    rig.step(2)

    assert rig.queries()[-2:] == [None, "like:wp0000"], "the back-off did not break the alternation"
    assert rig.like_searches()[-1] == ("like:wp0000", 1), "the failed page is retried, not skipped"


def test_the_combined_refill_still_stops_at_forty_five_calls_a_minute(connection: sqlite3.Connection) -> None:
    """For nothing, because a step is one call whichever strategy takes it. Driven the way the thread
    drives it, calling only when the wait is zero; the clock never moves."""
    rig = rig_over(
        connection,
        catalogue=catalogue_of(400),
        page_size=1,
        like_results={"wp0000": catalogue_of(90, prefix="lk")},
        steps=1,
    )
    rig.favourite("wp0000")
    rig.configure(api_calls_per_minute=CALLS_PER_MINUTE)

    for _ in range(90):
        if rig.refill.wait() == 0.0:
            rig.step()

    assert len(rig.wallhaven.searches) == CALLS_PER_MINUTE
    assert rig.refill.wait() == WINDOW_SECONDS
    assert {None, "like:wp0000"} <= set(rig.queries()), "both strategies ran inside the 45"


@pytest.mark.parametrize("demotion", [Verdict.BAN, Verdict.IGNORE])
def test_a_subject_that_stops_being_a_favourite_or_like_drops_out_of_the_rotation(
    connection: sqlite3.Connection, demotion: Verdict
) -> None:
    """**Verdict resolution**, not the raw log, and mid-walk: the walk abandons the pages it had left."""
    rig = liking(
        connection,
        {"wp0000": catalogue_of(8, prefix="la"), "wp0001": catalogue_of(8, prefix="lb")},
        page_size=2,
    )
    rig.favourite("wp0000", "wp0001")
    rig.step()
    walking_subject = rig.like_searches()[0][0]
    demoted = str(walking_subject).removeprefix("like:")

    rig.decide(demotion, demoted)
    rig.step(6)

    assert walking_subject not in rig.queries()[-6:]
    assert rig.like_searches()[-1][0] != walking_subject


def test_likes_are_subjects_and_neither_a_ban_nor_an_ignore_is(connection: sqlite3.Connection) -> None:
    """A log of **Likes** and no **Favourite** used never to search like: at all (#38)."""
    rig = liking(connection, {})
    rig.decide(Verdict.BAN, "wp0000")
    rig.decide(Verdict.IGNORE, "wp0001")
    rig.step(4)
    assert rig.queries() == [None] * 5, "with no Favourite or Like every step is random"

    rig.decide(Verdict.LIKE, "wp0001")
    rig.step(2)

    assert rig.queries()[-2:] == ["like:wp0001", None]


# -- lookalike turns by taste ------------------------------------------------------------------------


MOUNTAINS = tuple(f"wp{n:04d}" for n in range(40))
NEON = tuple(f"wp{n:04d}" for n in range(40, 45))


def tastes(*groups: Sequence[str]) -> FakeSimilarities:
    """Every pair inside one group alike, well within any radius, and nothing alike across groups."""
    return FakeSimilarities({(a, b): 0.99 for group in groups for a in group for b in group})


def walked(rig: Rig) -> list[str]:
    """The subject of every like: search, in order: with empty like: results, one per walk."""
    return [str(q).removeprefix("like:") for q, _ in rig.like_searches()]


def two_tastes(connection: sqlite3.Connection, like_walks: int) -> list[str]:
    """40 mountain **Favourites** and 5 neon ones, walked `like_walks` times."""
    rig = rig_over(
        connection,
        catalogue=catalogue_of(45),
        page_size=45,
        steps=1,
        similarities=tastes(MOUNTAINS, NEON),
        endless=True,
    )
    rig.favourite(*MOUNTAINS, *NEON)
    rig.step(2 * like_walks)
    subjects = walked(rig)
    assert len(subjects) == like_walks
    return subjects


def test_lookalike_turns_alternate_between_tastes_however_many_subjects_each_has(
    connection: sqlite3.Connection,
) -> None:
    """Turn by **Favourite** gave neon about one walk in nine and grew the **Banger** zone with mountains;
    turn by taste gives it every other one."""
    in_neon = [subject in NEON for subject in two_tastes(connection, like_walks=20)]

    assert in_neon == [in_neon[0], not in_neon[0]] * 10


def test_within_a_taste_every_subject_has_a_turn_before_any_has_a_second(
    connection: sqlite3.Connection,
) -> None:
    subjects = two_tastes(connection, like_walks=20)
    neon = [s for s in subjects if s in NEON]
    mountains = [s for s in subjects if s in MOUNTAINS]

    assert set(neon[:5]) == set(neon[5:]) == set(NEON)
    assert len(set(mountains)) == len(mountains) == 10


def test_a_new_subject_unlike_the_rest_has_the_next_lookalike_walk(connection: sqlite3.Connection) -> None:
    """Never walked is oldest of all, so a new taste is asked about at once, mid-rotation or not."""
    alike = ("wp0000", "wp0001", "wp0002")
    rig = rig_over(connection, catalogue=catalogue_of(4), steps=1, similarities=tastes(alike), endless=True)
    rig.favourite(*alike)
    rig.step(2)

    rig.decide(Verdict.LIKE, "wp0003")
    rig.step(2)

    assert walked(rig)[0] in alike
    assert walked(rig)[-1] == "wp0003"


@pytest.mark.parametrize(
    ("radius", "turns_for_the_odd_one_out"),
    [pytest.param("0.15", 3, id="two groups"), pytest.param("0.05", 2, id="three groups")],
)
def test_the_similarity_radius_setting_decides_the_groups(
    connection: sqlite3.Connection, radius: str, turns_for_the_odd_one_out: int
) -> None:
    """`wp0000` and `wp0001` are 0.1 apart: one taste at 0.15, two at 0.05. Read from the setting scoring
    uses, so retuning it retunes both."""
    near = FakeSimilarities({("wp0000", "wp0001"): 0.9, ("wp0001", "wp0000"): 0.9})
    rig = rig_over(connection, catalogue=catalogue_of(3), steps=1, similarities=near, endless=True)
    rig.configure(similarity_radius=radius)
    rig.favourite("wp0000", "wp0001", "wp0002")

    rig.step(12)

    assert walked(rig).count("wp0002") == turns_for_the_odd_one_out


class StatusProbe:
    """A **Similarity provider** that, whenever it is called, asks the Refill for its status from another
    thread: an answer means the Refill's lock was free. Otherwise no two subjects are alike."""

    def __init__(self) -> None:
        self.refill: Refill | None = None
        self.calls: list[tuple[str, ...]] = []
        self.lock_was_free: list[bool] = []

    def __call__(self, pool: Sequence[Wallpaper], decided: Sequence[Wallpaper]) -> NDArray[np.float32]:
        assert self.refill is not None
        self.calls.append(tuple(w.id for w in pool))
        reading = threading.Thread(target=self.refill.status, daemon=True)
        reading.start()
        reading.join(JOIN_TIMEOUT)
        self.lock_was_free.append(not reading.is_alive())
        return FakeSimilarities()(pool, decided)


def test_the_subjects_are_grouped_once_per_walk_taken_up_and_never_under_the_lock(tmp_path: Path) -> None:
    """Two subjects, three pages each: six like: steps take up two walks, and only those two group. The
    **Similarity provider** runs SQL, so it is never called with the lock held."""
    connections = storage.ThreadConnections(tmp_path / "wallpapi.db")
    storage.migrate(connections.get())
    wallhaven = FakeWallhavenClient(
        catalogue_of(2),
        page_size=2,
        like_results={"wp0000": catalogue_of(6, prefix="la"), "wp0001": catalogue_of(6, prefix="lb")},
        endless=True,
    )
    clock = FakeClock(FIXED_NOW)
    probe = StatusProbe()
    probe.refill = Refill(connections.get, wallhaven, probe, clock, SeededRandom(1))
    rig = Rig(connections.get(), probe.refill, wallhaven, clock)
    rig.step()
    rig.favourite("wp0000", "wp0001")

    rig.step(12)

    assert len(rig.like_searches()) == 2 * LIKE_PAGES_PER_SUBJECT
    assert probe.calls == [("wp0000", "wp0001")] * 2
    assert probe.lock_was_free == [True, True]


# -- grouping the lookalike subjects -----------------------------------------------------------------


def on_a_line(*positions: float) -> NDArray[np.float32]:
    """Subjects as points on a line, similarity falling off with distance: a generated matrix whose groups
    can be read off the positions."""
    points = np.array(positions, dtype=np.float32)
    return (1.0 - np.abs(points[:, None] - points[None, :])).astype(np.float32)


def test_each_subject_joins_the_first_leader_within_the_radius_or_leads_a_group_of_its_own() -> None:
    """Two tastes, interleaved in id order: the order the subjects come in does not split a taste."""
    assert similar_groups(on_a_line(0.0, 0.5, 0.02, 0.52, 0.04), radius=0.15) == [[0, 2, 4], [1, 3]]


def test_a_chain_of_near_neighbours_is_not_one_group() -> None:
    """a~b and b~c, but a and c are beyond the radius: connected components would give one group, and on
    the live log they put 24 of 28 subjects in one. Leaders are what keep a group at most 2r across."""
    assert similar_groups(on_a_line(0.0, 0.1, 0.2), radius=0.15) == [[0, 1], [2]]


def test_the_radius_decides_the_groups() -> None:
    chain = on_a_line(0.0, 0.1, 0.2)

    assert similar_groups(chain, radius=0.05) == [[0], [1], [2]]
    assert similar_groups(chain, radius=0.25) == [[0, 1, 2]]


def test_grouping_is_the_same_every_time_and_every_member_is_near_its_leader() -> None:
    """Over generated matrices: a group's first member is its leader, every member is within the radius of
    it, and every leader is beyond the radius of the leaders before it."""
    radius = 0.15
    for seed in range(20):
        similarities = on_a_line(*np.random.default_rng(seed).random(30).tolist())
        groups = similar_groups(similarities, radius=radius)

        assert similar_groups(similarities, radius=radius) == groups
        assert sorted(i for group in groups for i in group) == list(range(30))
        leaders = [group[0] for group in groups]
        for group in groups:
            assert group == sorted(group)
            assert all(similarities[member, group[0]] >= 1 - radius for member in group)
        for later, leader in enumerate(leaders):
            assert all(similarities[leader, earlier] < 1 - radius for earlier in leaders[:later])


def test_no_subjects_is_no_groups() -> None:
    assert similar_groups(np.zeros((0, 0), dtype=np.float32), radius=0.15) == []


# -- the workflow: saving the settings prunes ----------------------------------------------------------


def test_changing_the_filters_prunes_the_pool_in_the_same_save(db_path: Path) -> None:
    """What each **Filter** excludes is above; this is that the settings save prunes at all."""
    harness = make_harness(
        db_path,
        catalogue=(wallpaper("modest", width=2560, height=1440), wallpaper("huge", width=3840, height=2160)),
    )

    workflows.save_settings(
        harness.modules, shapes=(Shape(ratios=DEFAULT_ALLOWED_RATIOS, min_width=3840, min_height=2160),)
    )

    assert [w.id for w in pool.members(harness.connect())] == ["huge"]


@pytest.mark.parametrize("change", ["edit the default", "add a larger one and remove the default"])
def test_editing_or_removing_a_shape_prunes_the_pool_in_the_same_save(db_path: Path, change: str) -> None:
    """A **Shape** saved or removed from its own form prunes as the settings save does: what no listed
    **Shape** admits any more leaves at once."""
    harness = make_harness(
        db_path,
        catalogue=(wallpaper("modest", width=2560, height=1440), wallpaper("huge", width=3840, height=2160)),
    )
    default = settings.shape_key(settings.DEFAULT_SHAPES[0])
    ratios = ",".join(DEFAULT_ALLOWED_RATIOS)
    assert [w.id for w in pool.members(harness.connect())] == ["modest", "huge"]

    if change == "edit the default":
        workflows.save_shape(harness.modules, default, ratios=ratios, min_width=3840, min_height=2160)
    else:
        workflows.save_shape(harness.modules, "", ratios=ratios, min_width=3840, min_height=2160)
        assert [w.id for w in pool.members(harness.connect())] == ["modest", "huge"]
        workflows.remove_shape(harness.modules, default)

    assert [w.id for w in pool.members(harness.connect())] == ["huge"]


# -- the workflow: a Pool reset ------------------------------------------------------------------------


def test_a_pool_reset_empties_the_pool_discards_the_live_batch_and_lineup_and_evicts_what_it_purged(
    db_path: Path,
) -> None:
    """Every part in one write, then eviction after the commit: a purged thumbnail goes, a **Like**'s stays.
    The **Evidence log** carries over, and gains nothing for the **Line-up** thrown away, nor for the star
    held against it."""
    harness = make_harness(db_path, catalogue=catalogue_of(6))
    workflows.save_settings(harness.modules, batch_size=2, lineup_size=2)
    liked = submit_with(harness, {}).wallpapers[0].id
    judge(harness, **{liked: Verdict.LIKE})
    batch = live(harness)
    workflows.set_draft(harness.modules, batch.id, batch.wallpapers[0].id, Verdict.FAVOURITE)
    shown = harness.modules.lineups.next(harness.connect())
    assert isinstance(shown, Lineup)
    workflows.star_lineup_tile(harness.modules, shown.id, shown.wallpapers[0].id, starred=True)
    logged = len(evidence_log.judgements(harness.connect()))
    for w in catalogue_of(6):
        harness.modules.thumbnails.get(harness.connect(), w.id)

    reset = workflows.reset_pool(harness.modules)

    assert (reset.members, reset.batches_discarded, reset.lineups_discarded) == (4, 1, 1)
    assert len(reset.eviction.evicted) == 5
    assert pool.members(harness.connect()) == []
    assert workflows.submit(harness.modules, batch.id) == SubmissionRefused(
        reason=SubmissionRefused.Reason.UNKNOWN_BATCH
    )
    assert workflows.pick(harness.modules, shown.id, None) == LineupRefused(
        reason=LineupRefused.Reason.UNKNOWN_LINEUP
    )
    assert len(evidence_log.judgements(harness.connect())) == logged
    assert {p.stem for p in harness.modules.thumbnails.directory.iterdir()} == {liked}
    assert evidence_log.resolve(harness.connect(), [liked])[liked].verdict is Verdict.LIKE


def test_what_a_pool_reset_purged_may_be_admitted_again(db_path: Path) -> None:
    """A purged **Wallpaper** leaves no trace in the **Evidence log**, so the refill may bring it back. Two
    steps: the walk in progress finds its next page empty, and the fresh one starts at page one."""
    harness = make_harness(db_path, catalogue=catalogue_of(6))

    workflows.reset_pool(harness.modules)
    harness.fill_pool(2)

    assert pool.members(harness.connect()) == list(catalogue_of(6))
