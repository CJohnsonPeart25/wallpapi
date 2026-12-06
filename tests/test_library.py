"""**Favourites** landing in the **Library**, through `library` alone with the fake writer.

The **Library** is derived from the **Decision log**: a **Favourite** with no file gets one, and a file whose
**Wallpaper** is no longer a **Favourite** loses it. That makes `reconcile` idempotent, which is what lets a
failed download simply be retried. A real in-memory database; **Wallpapers** are admitted and **Verdicts**
recorded as `pool` and `evidence_log` do. The last section is the workflows calling it at the right moments,
on `make_harness`, because what it checks is a workflow's post-commit tail.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.conftest import FIXED_NOW, Harness, LibraryRig, favourite_ids, library_rig, live, make_harness
from tests.fakes import FakeLibraryWriter, catalogue_of, wallpaper
from wallpapi import evidence_log, library, lineup, settings, storage, workflows
from wallpapi.batches import Batch
from wallpapi.evidence_log import HistoryEntry
from wallpapi.library import Library
from wallpapi.lineup import Gauntleted, Lineup, Ordered, Picked
from wallpapi.model import Verdict
from wallpapi.taste.shape import Shape

ONE, TWO, THREE = (w.id for w in catalogue_of(3))


@pytest.fixture
def writer() -> FakeLibraryWriter:
    return FakeLibraryWriter()


@pytest.fixture
def rig(tmp_path: Path, writer: FakeLibraryWriter) -> Iterator[LibraryRig]:
    with library_rig(tmp_path, writer, catalogue_of(3)) as made:
        yield made


def test_a_favourite_is_downloaded_into_the_library_path(rig: LibraryRig, writer: FakeLibraryWriter) -> None:
    """The full-resolution image, never the thumbnail, under the Wallhaven ID and the URL's extension."""
    rig.decide(Verdict.FAVOURITE, ONE)

    reconciled = rig.reconcile()

    assert reconciled.written == (ONE,)
    (written,) = writer.written
    assert written.wallpaper_id == ONE
    assert written.source_url == wallpaper(ONE).full_url
    assert written.destination == (rig.library_path / f"{ONE}.jpg").resolve()
    assert writer.removed == []


def test_likes_bans_and_ignores_never_write(rig: LibraryRig, writer: FakeLibraryWriter) -> None:
    rig.decide(Verdict.LIKE, ONE)
    rig.decide(Verdict.BAN, TWO)
    rig.decide(Verdict.IGNORE, THREE)

    rig.reconcile()

    assert writer.written == []
    assert writer.removed == []


@pytest.mark.parametrize("replacement", [Verdict.LIKE, Verdict.IGNORE, Verdict.BAN])
def test_replacing_a_favourite_removes_the_file_wallpapi_wrote(
    rig: LibraryRig, writer: FakeLibraryWriter, replacement: Verdict
) -> None:
    """Nothing is downloaded again for it, either."""
    rig.decide(Verdict.FAVOURITE, ONE)
    rig.reconcile()
    written = writer.written[0].destination

    rig.decide(replacement, ONE)

    assert rig.reconcile().removed == (ONE,)
    assert writer.removed == [written]
    assert len(writer.written) == 1


def test_a_removal_takes_its_recorded_path_and_nothing_else(
    rig: LibraryRig, writer: FakeLibraryWriter
) -> None:
    """Clearing the **Library** and rewriting it would pass the test above and fail this one. Two files is
    also what shows the path deleted is the recorded row's (invariant 9), not one recomputed here."""
    rig.decide(Verdict.FAVOURITE, ONE, TWO)
    rig.reconcile()
    recorded = {w.wallpaper_id: w.destination for w in writer.written}

    rig.decide(Verdict.BAN, TWO)
    rig.reconcile()

    assert writer.removed == [recorded[TWO]]
    assert recorded[TWO] != recorded[ONE]


def test_a_write_that_fails_is_reported_and_retried_by_the_next_reconciliation(
    rig: LibraryRig, writer: FakeLibraryWriter
) -> None:
    """Collected rather than raised, with no bookkeeping of its own: the **Favourite** with no file is the
    record of what is left to do."""
    rig.decide(Verdict.FAVOURITE, ONE)
    writer.fail_for.add(ONE)

    assert rig.reconcile().failed == (ONE,)
    assert writer.written == []

    writer.fail_for.clear()

    assert rig.reconcile().written == (ONE,)
    assert [w.wallpaper_id for w in writer.written] == [ONE]


def test_reconciling_again_writes_nothing_new(rig: LibraryRig, writer: FakeLibraryWriter) -> None:
    rig.decide(Verdict.FAVOURITE, ONE)
    rig.reconcile()

    first = rig.reconcile()
    second = rig.reconcile()

    assert first == second
    assert (first.written, first.removed, first.failed) == ((), (), ())
    assert len(writer.written) == 1


def test_the_record_outlives_the_library_that_wrote_it(rig: LibraryRig, writer: FakeLibraryWriter) -> None:
    """A restart: the recorded path is in the database, not in memory."""
    rig.decide(Verdict.FAVOURITE, ONE)
    rig.reconcile()
    written = writer.written[0].destination
    restarted = FakeLibraryWriter()

    rig.decide(Verdict.LIKE, ONE)
    Library(restarted, rig.clock).reconcile(rig.connection, rig.library_path)

    assert restarted.written == []
    assert restarted.removed == [written]


def test_favouriting_again_after_a_removal_writes_the_file_afresh(
    rig: LibraryRig, writer: FakeLibraryWriter
) -> None:
    rig.decide(Verdict.FAVOURITE, ONE)
    rig.reconcile()
    rig.decide(Verdict.LIKE, ONE)
    rig.reconcile()

    rig.decide(Verdict.FAVOURITE, ONE)
    rig.reconcile()

    assert [w.wallpaper_id for w in writer.written] == [ONE, ONE]
    assert writer.removed == [writer.written[0].destination]


def test_a_file_is_recorded_as_written_at_utc_from_the_clock(rig: LibraryRig) -> None:
    """Invariant 5: `written_at` is an ISO 8601 UTC string from the injected clock, never the machine's."""
    rig.clock.advance(3600)
    rig.decide(Verdict.FAVOURITE, ONE)

    rig.reconcile()

    (stored,) = [row["written_at"] for row in rig.connection.execute("SELECT written_at FROM library_files")]
    assert stored == (FIXED_NOW + dt.timedelta(hours=1)).isoformat()
    assert dt.datetime.fromisoformat(stored).tzinfo == dt.UTC


def test_a_wallhaven_id_that_cannot_name_a_file_is_a_failure_and_no_download(tmp_path: Path) -> None:
    """Refused before any download. The **Favourite** stands and is reported as failed: taste does not
    depend on wallpapi being able to name a file."""
    writer = FakeLibraryWriter()
    with library_rig(tmp_path, writer, (wallpaper("wp/0001"),)) as rig:
        rig.decide(Verdict.FAVOURITE, "wp/0001")

        pulled = rig.download_favourites()

        assert writer.written == []
        assert pulled.written == ()
        assert pulled.failed == ("wp/0001",)
        assert rig.reconcile().failed == ("wp/0001",)


# -- pulling every Favourite back down ---------------------------------------------------------------


def test_a_favourite_whose_file_is_not_on_this_disk_is_downloaded_again(
    rig: LibraryRig, writer: FakeLibraryWriter
) -> None:
    """ "I move devices and bring the db." The row is right and the file is simply not here, which is what
    the fake writer's paths always are: reconciling finds nothing to do and the download finds it all."""
    rig.decide(Verdict.FAVOURITE, ONE, TWO)
    rig.reconcile()
    assert rig.reconcile().written == ()

    pulled = rig.download_favourites()

    assert sorted(pulled.written) == [ONE, TWO]
    assert (pulled.skipped, pulled.failed) == ((), ())
    assert sorted(w.wallpaper_id for w in writer.written) == [ONE, ONE, TWO, TWO]


def test_downloading_favourites_writes_only_favourites_and_never_deletes(
    rig: LibraryRig, writer: FakeLibraryWriter
) -> None:
    """One way only, and **Verdict resolution** decides what is a **Favourite**: one taken back, and one
    never given, are neither written nor touched again."""
    rig.decide(Verdict.FAVOURITE, ONE, TWO)
    rig.decide(Verdict.IGNORE, THREE)
    rig.reconcile()
    rig.decide(Verdict.LIKE, TWO)
    rig.reconcile()
    removed_by_the_edit = list(writer.removed)

    pulled = rig.download_favourites()

    assert pulled.written == (ONE,)
    assert writer.removed == removed_by_the_edit


def test_a_download_that_fails_is_reported_and_retried_by_the_next_run(
    rig: LibraryRig, writer: FakeLibraryWriter
) -> None:
    """Collected rather than raised. The **Favourite** with no file is the record of what is left to do, so
    pressing the button again is the whole retry."""
    rig.decide(Verdict.FAVOURITE, ONE, TWO)
    writer.fail_for.add(ONE)

    first = rig.download_favourites()

    assert first.failed == (ONE,)
    assert first.written == (TWO,)

    writer.fail_for.clear()
    second = rig.download_favourites()

    assert second.failed == ()
    assert sorted(second.written) == [ONE, TWO]


def test_past_the_parameter_limit_favourites_download_in_id_order_and_reconciling_removes_the_unfavoured(
    tmp_path: Path, writer: FakeLibraryWriter
) -> None:
    """Every **Favourite** is bound by id, so their count is not bounded by anything the **Library** holds.
    SQLite's limit is lowered below them, so they span several statements. Each kind of row is here: a
    **Favourite** with its file recorded, one without, and a file whose **Wallpaper** is a **Favourite** no
    longer. The ones without a recorded file sort before the ones with, so the rows come back in id order
    only if the two reads are merged by id, as the one statement they replace ordered them."""
    with library_rig(tmp_path, writer, catalogue_of(10)) as rig:
        rig.decide(Verdict.FAVOURITE, "wp0003", "wp0004", "wp0005", "wp0006", "wp0007", "wp0008")
        rig.reconcile()
        rig.decide(Verdict.LIKE, "wp0004", "wp0007")
        # Seven now, where the first reconciliation bound six: SQLite checks the limit when it prepares a
        # statement, and the connection's cache would hand back the six-placeholder one already prepared.
        rig.decide(Verdict.FAVOURITE, "wp0000", "wp0002", "wp0009")
        rig.connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 2)

        pulled = rig.download_favourites()
        reconciled = rig.reconcile()

    assert pulled.written == ("wp0000", "wp0002", "wp0003", "wp0005", "wp0006", "wp0008", "wp0009")
    assert (pulled.skipped, pulled.failed) == ((), ())
    assert reconciled.removed == ("wp0004", "wp0007")
    assert (reconciled.written, reconciled.failed) == ((), ())


# -- what the rotation reads -----------------------------------------------------------------------------


def test_each_favourite_comes_with_its_date_added_and_its_recorded_file(rig: LibraryRig) -> None:
    rig.decide(Verdict.FAVOURITE, TWO)
    rig.clock.advance(60)
    rig.decide(Verdict.FAVOURITE, ONE)
    rig.decide(Verdict.LIKE, THREE)
    rig.reconcile()

    files = library.favourite_files(rig.connection, rig.library_path)

    added = {each.wallpaper_id: each.decided_at for each in evidence_log.favourites(rig.connection)}
    assert [(each.wallpaper_id, each.added_at, each.path) for each in files] == [
        (ONE, added[ONE], (rig.library_path / f"{ONE}.jpg").resolve()),
        (TWO, added[TWO], (rig.library_path / f"{TWO}.jpg").resolve()),
    ]
    assert added[TWO] < added[ONE]


def test_each_favourite_comes_with_its_wallpaper_s_size_for_the_match(
    tmp_path: Path, writer: FakeLibraryWriter
) -> None:
    """From the read that fetches its file, not a second resolution of the **Favourites** (invariant 4)."""
    portrait, landscape = (
        wallpaper("wp0001", width=2160, height=3840),
        wallpaper("wp0002", width=5120, height=2880),
    )
    with library_rig(tmp_path, writer, (landscape,)) as made:
        with storage.write(made.connection) as write:
            portrait_too = (
                *settings.DEFAULT_SHAPES,
                Shape(ratios=("9x16",), min_width=1080, min_height=1920),
            )
            assert isinstance(settings.update(write, shapes=portrait_too), settings.Settings)
        made.admit((portrait,))
        made.decide(Verdict.FAVOURITE, "wp0001", "wp0002")

        files = library.favourite_files(made.connection, made.library_path)

    assert [(each.wallpaper_id, each.width, each.height, each.path) for each in files] == [
        ("wp0001", 2160, 3840, None),
        ("wp0002", 5120, 2880, None),
    ]


def test_a_favourite_with_no_recorded_file_has_no_path(rig: LibraryRig) -> None:
    rig.decide(Verdict.FAVOURITE, ONE)

    (only,) = library.favourite_files(rig.connection, rig.library_path)

    assert only.path is None


def test_a_recorded_file_outside_todays_library_path_has_no_path(rig: LibraryRig, tmp_path: Path) -> None:
    """The guard first, as for the **Favourite** download: no path outside the **Library** is ever stat-ed."""
    rig.decide(Verdict.FAVOURITE, ONE)
    rig.reconcile()

    (only,) = library.favourite_files(rig.connection, tmp_path / "Moved")

    assert only.path is None


def test_only_a_regular_file_is_on_disk(tmp_path: Path) -> None:
    held = tmp_path / "held.jpg"
    held.write_bytes(b"jpeg")
    (tmp_path / "folder.jpg").mkdir()

    assert library.on_disk(held)
    assert not library.on_disk(tmp_path / "gone.jpg")
    assert not library.on_disk(tmp_path / "folder.jpg")


# -- what the Library page reads ------------------------------------------------------------------------


def test_the_library_page_reads_each_favourite_as_its_wallpaper_newest_first(rig: LibraryRig) -> None:
    """The whole **Wallpaper**, for its thumbnail and its size, with its date added; a **Like** is not one."""
    rig.decide(Verdict.FAVOURITE, TWO)
    rig.clock.advance(60)
    rig.decide(Verdict.FAVOURITE, ONE)
    rig.clock.advance(60)
    rig.decide(Verdict.LIKE, THREE)

    shown = library.favourites(rig.connection)

    assert [(each.wallpaper, each.added_at) for each in shown] == [
        (wallpaper(ONE), FIXED_NOW + dt.timedelta(seconds=60)),
        (wallpaper(TWO), FIXED_NOW),
    ]


def test_the_library_page_reads_no_favourites_as_none(rig: LibraryRig) -> None:
    rig.decide(Verdict.LIKE, ONE)

    assert library.favourites(rig.connection) == ()


# -- the workflows call it after the Decision log commits ----------------------------------------------


def library_harness(db_path: Path, library_path: Path, count: int) -> Harness:
    harness = make_harness(db_path, catalogue=catalogue_of(count))
    workflows.save_settings(harness.modules, batch_size=count, library_path=library_path)
    return harness


def test_a_submitted_favourite_is_written_after_the_evidence_log_commits(
    db_path: Path, tmp_path: Path
) -> None:
    """A failed download cannot roll the **Evidence log** back; the next submission's reconciliation picks
    the **Favourite** up."""
    harness = library_harness(db_path, tmp_path / "Library", 2)
    batch = live(harness)
    failing, written = (w.id for w in batch.wallpapers)
    harness.library.fail_for.add(failing)
    workflows.set_all_drafts(harness.modules, batch.id, Verdict.FAVOURITE)

    workflows.submit(harness.modules, batch.id)

    assert [w.wallpaper_id for w in harness.library.written] == [written]
    assert favourite_ids(harness.connect()) == sorted([failing, written])

    harness.library.fail_for.clear()

    assert harness.modules.library.reconcile(
        harness.connect(), settings.get(harness.connect()).library_path
    ).written == (failing,)


def test_a_history_edit_takes_the_file_away(db_path: Path, tmp_path: Path) -> None:
    harness = library_harness(db_path, tmp_path / "Library", 1)
    batch = live(harness)
    workflows.set_all_drafts(harness.modules, batch.id, Verdict.FAVOURITE)
    workflows.submit(harness.modules, batch.id)
    shown = batch.wallpapers[0].id

    assert isinstance(workflows.edit_verdict(harness.modules, shown, Verdict.LIKE), HistoryEntry)

    assert harness.library.removed == [harness.library.written[0].destination]


@pytest.mark.parametrize("select_none", [False, True], ids=["unmarking the tile", "select-none"])
def test_unmarking_a_reshown_favourite_takes_its_file_away(
    db_path: Path, tmp_path: Path, select_none: bool
) -> None:
    """The **Batch** half of ADR 0015: a **Favourite** decided from **History** comes up marked, and the
    **Ignore** written when it is unmarked and submitted is the latest entry, which the **Library** follows.
    Select-none is a decision about the pre-filled tiles too."""
    harness = library_harness(db_path, tmp_path / "Library", 8)
    assert isinstance(workflows.edit_verdict(harness.modules, ONE, Verdict.FAVOURITE), HistoryEntry)
    batch = live(harness)
    written = harness.library.written[0].destination
    assert batch.drafts == {ONE: Verdict.FAVOURITE}

    if select_none:
        assert isinstance(workflows.set_all_drafts(harness.modules, batch.id, None), Batch)
    else:
        assert isinstance(workflows.set_draft(harness.modules, batch.id, ONE, None), Batch)
    workflows.submit(harness.modules, batch.id)

    assert evidence_log.resolve(harness.connect(), [ONE])[ONE].verdict is Verdict.IGNORE
    assert harness.library.removed == [written]


def live_lineup(harness: Harness) -> Lineup:
    """The live **Line-up**, drawn if there is none, as an answer is followed by the next."""
    shown = harness.modules.lineups.next(harness.connect())
    assert isinstance(shown, Lineup), shown
    return shown


def test_a_lineup_answered_with_a_star_reconciles_the_library_after_the_evidence_log_commits(
    db_path: Path, tmp_path: Path
) -> None:
    """The **Pick**'s tail, as a submission's: a failed download leaves the **Judgement** standing. Only an
    answer with a star reconciles, since only it changes a **Favourite**: an unstarred one leaves the failed
    download alone, and the next starred one picks it up beside its own."""
    harness = library_harness(db_path, tmp_path / "Library", 8)
    first = live_lineup(harness)
    failing = first.wallpapers[0].id
    harness.library.fail_for.add(failing)
    assert isinstance(workflows.star_lineup_tile(harness.modules, first.id, failing, starred=True), Lineup)

    assert workflows.pick(harness.modules, first.id, first.wallpapers[1].id) == Picked(
        lineup_id=first.id, winner=first.wallpapers[1].id, starred=(failing,)
    )

    assert harness.library.written == []
    assert favourite_ids(harness.connect()) == [failing]

    harness.library.fail_for.clear()
    unstarred = live_lineup(harness)
    workflows.pick(harness.modules, unstarred.id, None)

    assert harness.library.written == []

    starred = live_lineup(harness)
    workflows.star_lineup_tile(harness.modules, starred.id, starred.wallpapers[0].id, starred=True)
    workflows.pick(harness.modules, starred.id, None)

    assert sorted(w.wallpaper_id for w in harness.library.written) == sorted(
        [failing, starred.wallpapers[0].id]
    )


def test_a_gauntlet_draws_the_next_around_its_winner_then_reconciles_the_library_only_when_starred(
    db_path: Path, tmp_path: Path
) -> None:
    """**Gauntlet**'s tail: the next **Line-up** is drawn as the answer commits, keeping the winner where it
    won, so the page's next ask finds it live; after "none of these" nothing is drawn until asked. A starred
    answer then reconciles, a failed download leaving the **Judgement** standing; an unstarred one, or a
    "none of these", leaves the failed download alone, and the next starred one picks it up beside its own."""
    harness = library_harness(db_path, tmp_path / "Library", 8)
    first = live_lineup(harness)
    _, b, _, d = (w.id for w in first.wallpapers)
    harness.library.fail_for.add(d)
    workflows.star_lineup_tile(harness.modules, first.id, d, starred=True)

    answered = workflows.gauntlet(harness.modules, first.id, b)

    assert isinstance(answered, Gauntleted)
    assert answered.starred == (d,)
    second = lineup.live(harness.connect())
    assert second is not None
    assert (second.champion, second.streak, second.wallpapers[1].id) == (b, 1, b)
    assert favourite_ids(harness.connect()) == [d]
    assert harness.library.written == []

    harness.library.fail_for.clear()
    workflows.gauntlet(harness.modules, second.id, b)
    third = lineup.live(harness.connect())
    assert third is not None
    assert (third.champion, third.streak) == (b, 2)
    workflows.gauntlet(harness.modules, third.id, None)

    assert lineup.live(harness.connect()) is None
    assert harness.library.written == []

    starred = live_lineup(harness)
    workflows.star_lineup_tile(harness.modules, starred.id, starred.wallpapers[0].id, starred=True)
    workflows.gauntlet(harness.modules, starred.id, None)

    assert sorted(w.wallpaper_id for w in harness.library.written) == sorted([d, starred.wallpapers[0].id])


def test_an_order_answered_with_a_star_reconciles_the_library_whether_ranking_or_submitting_answered_it(
    db_path: Path, tmp_path: Path
) -> None:
    """**Order**'s tail, as a **Pick**'s: the rank that leaves only the last tile unranked answers it, and so
    does a submit. A starred answer reconciles after the **Judgement** commits, a failed download leaving it
    standing; an unstarred one, answered either way, leaves the failed download alone, and the next starred
    one picks it up beside its own."""
    harness = library_harness(db_path, tmp_path / "Library", 8)
    first = live_lineup(harness)
    a, b, c, d = (w.id for w in first.wallpapers)
    harness.library.fail_for.add(d)
    workflows.star_lineup_tile(harness.modules, first.id, d, starred=True)
    for w in (b, a):
        assert isinstance(workflows.rank_lineup_tile(harness.modules, first.id, w, ranked=True), Lineup)

    assert workflows.rank_lineup_tile(harness.modules, first.id, c, ranked=True) == Ordered(
        lineup_id=first.id, ranked=(b, a, c, d), starred=(d,)
    )
    assert favourite_ids(harness.connect()) == [d]
    assert harness.library.written == []

    harness.library.fail_for.clear()
    submitted = live_lineup(harness)
    workflows.order(harness.modules, submitted.id)
    completed = live_lineup(harness)
    for w in completed.wallpapers[:3]:
        workflows.rank_lineup_tile(harness.modules, completed.id, w.id, ranked=True)

    assert len(evidence_log.judgements(harness.connect())) == 3
    assert harness.library.written == []

    starred = live_lineup(harness)
    workflows.star_lineup_tile(harness.modules, starred.id, starred.wallpapers[1].id, starred=True)
    assert workflows.order(harness.modules, starred.id) == Ordered(
        lineup_id=starred.id, ranked=(), starred=(starred.wallpapers[1].id,)
    )
    assert sorted(w.wallpaper_id for w in harness.library.written) == sorted([d, starred.wallpapers[1].id])
