"""The rotation, driven through its seam: a real database, the fake **Desktop**, a clock moved by hand.

Each **Display** walks its **ring** of available **Favourites** by date added, and every **Display**
due at a **tick** changes on it. Everything is checked through what the fake **Desktop** was asked to show.
On a rig, not the harness (invariant 14): the **Library** over the same in-memory database records each
**Favourite**'s file, and since the fake writer writes nothing, a test puts the file on the disk itself.
"""

from __future__ import annotations

import datetime as dt
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from tests.conftest import LibraryRig, library_rig
from tests.fakes import FakeDesktop, FakeLibraryWriter, catalogue_of, wallpaper
from wallpapi import rotation, settings, storage
from wallpapi.desktop import Display, FitMode
from wallpapi.model import Verdict
from wallpapi.taste.match import Match
from wallpapi.taste.ring import Mode
from wallpapi.taste.rng import SeededRandom
from wallpapi.taste.shape import Shape

LEFT = Display(r"\\?\DISPLAY#LEFT", x=-1920, y=0, width=1920, height=1080)
RIGHT = Display(r"\\?\DISPLAY#RIGHT", x=0, y=0, width=1920, height=1080)

INTERVAL = 30
"""Seconds: one of the listed intervals, so a test can step whole intervals by hand."""

SEED = 7
"""The rotation's random source's seed: random **laps** are the same on every run."""


@dataclass
class RotationRig:
    """The rotation over a `LibraryRig`'s database and clock, showing on a fake **Desktop**."""

    library: LibraryRig
    writer: FakeLibraryWriter
    desktop: FakeDesktop = field(default_factory=lambda: FakeDesktop(LEFT, RIGHT))

    def __post_init__(self) -> None:
        self.rotation = rotation.Rotation(self.desktop, self.library.clock, SeededRandom(SEED))
        self.save(library_path=str(self.library.library_path), rotation_interval=str(INTERVAL))

    def save(self, **fields: str) -> None:
        with storage.write(self.library.connection) as write:
            assert isinstance(settings.update(write, **fields), settings.Settings)

    def judge(self, verdict: Verdict, wallpaper_id: str) -> None:
        """A **Verdict** from **History**, then the **Library** reconciled, as the workflow does."""
        self.library.decide(verdict, wallpaper_id)
        self.library.reconcile()


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[RotationRig]:
    writer = FakeLibraryWriter()
    with library_rig(tmp_path, writer, catalogue_of(6)) as made:
        yield RotationRig(made, writer)


def _favourite(rig: RotationRig, *wallpaper_ids: str, on_disk: bool = True) -> None:
    """Make each a **Favourite** from **History**, a second apart, so their date added follows the order
    given; put each recorded file on the disk unless told not to."""
    for wallpaper_id in wallpaper_ids:
        rig.judge(Verdict.FAVOURITE, wallpaper_id)
        rig.library.clock.advance(1)
    if on_disk:
        for written in rig.writer.written:
            if written.wallpaper_id in wallpaper_ids:
                written.destination.parent.mkdir(parents=True, exist_ok=True)
                written.destination.write_bytes(b"jpeg")


def _tick(rig: RotationRig) -> None:
    rig.rotation.tick(rig.library.connection)


def _shown(rig: RotationRig, display: Display) -> list[str]:
    """The **Wallpapers** shown on one **Display**, by id, in order."""
    return [name.split(".")[0] for name in rig.desktop.shown_on(display.id)]


def _next_interval(rig: RotationRig) -> None:
    rig.library.clock.advance(INTERVAL)
    _tick(rig)


def _seconds_to_grid(rig: RotationRig, interval: int = INTERVAL) -> float:
    """Seconds from now to the next moment that is whole intervals from the Unix epoch: the shared schedule
    every **Display** on that interval changes on."""
    elapsed = rig.library.clock.now().timestamp()
    return interval - elapsed % interval


def _to_grid(rig: RotationRig) -> None:
    """Move the clock to the next point on the shared schedule and tick."""
    rig.library.clock.advance(_seconds_to_grid(rig))
    _tick(rig)


def _pause(rig: RotationRig) -> None:
    """Pause for all, as the workflow does: the setting and every **Display**'s schedule in one write."""
    with storage.write(rig.library.connection) as write:
        assert isinstance(settings.update(write, rotation_paused="on"), settings.Settings)
        rig.rotation.pause_all(write)


def _resume(rig: RotationRig) -> None:
    """Resume for all, as the workflow does."""
    with storage.write(rig.library.connection) as write:
        assert isinstance(settings.update(write, rotation_paused="off"), settings.Settings)
        rig.rotation.resume_all(write)


def _press_next(rig: RotationRig) -> None:
    """Next for all, as the workflow does: it changes no setting."""
    with storage.write(rig.library.connection) as write:
        rig.rotation.next_all(write)


def _unlink(rig: RotationRig) -> None:
    with storage.write(rig.library.connection) as write:
        rig.rotation.unlink_all(write)


def _link(rig: RotationRig) -> None:
    with storage.write(rig.library.connection) as write:
        rig.rotation.link_all(write)


def _own_interval(rig: RotationRig, display: Display, seconds: int) -> None:
    """An unlinked **Display**'s own interval, saved as the page posts it."""
    with storage.write(rig.library.connection) as write:
        saved = rig.rotation.save_display(
            write, display.id, mode="date_added", interval=str(seconds), match=Match.AT_LEAST.value
        )
        assert saved is None


def _press(rig: RotationRig, control: str, display: Display) -> None:
    """One **Display**'s Next, Pause, Resume, Unlink or Link, as the workflow does."""
    with storage.write(rig.library.connection) as write:
        getattr(rig.rotation, f"{control}_display")(write, display.id)


def _changes_over(rig: RotationRig, seconds: int, *displays: Display) -> dict[int, list[str]]:
    """Tick once a second for `seconds` seconds; at each second something changed, which **Displays** did,
    by name in alphabetical order."""
    names = {display.id: display.id.rsplit("#", 1)[1] for display in displays}
    changes: dict[int, list[str]] = {}
    for second in range(1, seconds + 1):
        before = len(rig.desktop.shown)
        rig.library.clock.advance(1)
        _tick(rig)
        changed = sorted(
            names[display_id] for display_id, _ in rig.desktop.shown[before:] if display_id in names
        )
        if changed:
            changes[second] = changed
    return changes


def _to_minute(rig: RotationRig) -> None:
    """Move the clock to the next whole minute and tick, so a count from there starts clean."""
    rig.library.clock.advance(_seconds_to_grid(rig, 60))
    _tick(rig)


def test_each_display_walks_its_favourites_by_date_added_and_wraps_to_the_oldest(
    rig: RotationRig,
) -> None:
    # Added in an order that is not their id order.
    _favourite(rig, "wp0003", "wp0001", "wp0002")

    _tick(rig)
    for _ in range(3):
        _next_interval(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0003", "wp0001", "wp0002", "wp0003"]


def test_displays_due_on_one_tick_change_together_and_not_before(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)

    rig.library.clock.advance(_seconds_to_grid(rig) - 1)
    _tick(rig)
    assert len(rig.desktop.shown) == 2, "nothing is due a second early"

    rig.library.clock.advance(1)
    _tick(rig)

    assert rig.desktop.shown[2:] == [
        (LEFT.id, rig.desktop.shown[2][1]),
        (RIGHT.id, rig.desktop.shown[3][1]),
    ]
    assert _shown(rig, LEFT)[-1] == _shown(rig, RIGHT)[-1] == "wp0002"


def test_a_late_tick_keeps_the_schedule_on_whole_intervals(rig: RotationRig) -> None:
    """The next change is the next point on the shared schedule, not one interval from when the **tick**
    ran, so a slow tick never pushes a **Display** out of step with the others."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)

    rig.library.clock.advance(_seconds_to_grid(rig) + 13)
    _tick(rig)
    rig.library.clock.advance(INTERVAL - 13)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002", "wp0003"]


def test_a_display_attached_late_changes_with_the_others_on_the_shared_schedule(rig: RotationRig) -> None:
    """Its first picture shows at once, and its next change is the others' (vjs.18), not one interval from
    when it was attached."""
    rig.desktop.attached.remove(RIGHT)
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)

    rig.library.clock.advance(_seconds_to_grid(rig) - 7)
    rig.desktop.attached.append(RIGHT)
    _tick(rig)
    assert _shown(rig, RIGHT) == ["wp0001"]

    _to_grid(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002"]


def test_a_display_refused_and_retried_a_tick_later_changes_with_the_others(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002")
    rig.desktop.failing.add(RIGHT.id)
    _tick(rig)

    rig.desktop.failing.clear()
    rig.library.clock.advance(1)
    _tick(rig)
    _to_grid(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002"]


def test_nothing_is_shown_until_a_favourite_is_available_and_then_at_once(rig: RotationRig) -> None:
    """A new user's desktop stays exactly as it was; their first **Favourite** with a file on disk shows on
    the next **tick**, not an interval later."""
    _tick(rig)
    _favourite(rig, "wp0001", on_disk=False)
    _tick(rig)
    assert rig.desktop.shown == []

    _favourite(rig, "wp0002")
    _tick(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0002"]


def test_a_favourite_whose_file_is_missing_is_passed_over(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    _favourite(rig, "wp0002", on_disk=False)
    _favourite(rig, "wp0003")

    _tick(rig)
    _next_interval(rig)
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0003", "wp0001"]


def test_a_new_favourite_joins_the_ring_where_its_date_added_puts_it(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)
    _next_interval(rig)

    _favourite(rig, "wp0003")
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002", "wp0003"]


def test_a_favourite_overturned_in_history_leaves_the_ring_and_the_walk_carries_on_from_it(
    rig: RotationRig,
) -> None:
    """Not back to the oldest: on from where the picture shown sat, though it is no longer in the ring."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _next_interval(rig)

    rig.judge(Verdict.BAN, "wp0002")
    _next_interval(rig)
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002", "wp0003", "wp0001"]


def test_a_display_with_nothing_left_keeps_what_it_shows(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)

    rig.judge(Verdict.LIKE, "wp0001")
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001"]


def test_a_ring_of_one_comes_round_to_the_same_picture(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)

    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0001"]


def test_rotation_off_touches_no_display(rig: RotationRig) -> None:
    rig.save(rotation="off")
    _favourite(rig, "wp0001")

    _tick(rig)

    assert rig.desktop.shown == []


def test_a_display_attached_later_is_shown_a_picture_on_the_next_tick(rig: RotationRig) -> None:
    rig.desktop.attached.remove(RIGHT)
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)

    rig.desktop.attached.append(RIGHT)
    rig.library.clock.advance(1)
    _tick(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001"]


def test_a_display_the_desktop_refuses_is_tried_again_from_where_it_was(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002")
    rig.desktop.failing.add(RIGHT.id)
    _tick(rig)

    rig.desktop.failing.clear()
    rig.library.clock.advance(1)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001"]
    assert _shown(rig, RIGHT) == ["wp0001"]


def test_a_loop_told_to_stop_before_its_first_tick_shows_nothing(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    stop = threading.Event()
    stop.set()

    rotation.rotation_loop(rig.rotation, lambda: rig.library.connection, stop)

    assert rig.desktop.shown == []


def test_pause_holds_every_display_however_long_the_clock_runs(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)

    _pause(rig)
    for _ in range(5):
        _next_interval(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001"]


def test_a_display_attached_while_paused_shows_its_first_picture_and_then_holds(rig: RotationRig) -> None:
    rig.desktop.attached.remove(RIGHT)
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)
    _pause(rig)

    rig.desktop.attached.append(RIGHT)
    for _ in range(3):
        _next_interval(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001"]


def test_a_pause_that_lands_in_the_middle_of_a_tick_still_holds(rig: RotationRig) -> None:
    """The **tick** reads the settings, shows, then writes: a Pause pressed between its read and its write
    must not be undone by a next change worked out before it."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)

    rig.desktop.while_showing = lambda: _pause(rig)
    for _ in range(3):
        _next_interval(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002"]


def test_resume_puts_every_display_back_on_the_shared_schedule(rig: RotationRig) -> None:
    """Its next change is the first point on the schedule after the press, however short that leaves the
    picture held (Cameron's ruling on vjs.18), and from then on it changes with the others."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _pause(rig)
    rig.library.clock.advance(2 * INTERVAL + _seconds_to_grid(rig) - 3)
    _tick(rig)

    _resume(rig)
    rig.library.clock.advance(2)
    _tick(rig)
    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001"], "nothing is due a second early"

    rig.library.clock.advance(1)
    _tick(rig)
    _next_interval(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002", "wp0003"]


def test_next_moves_every_display_on_at_the_next_tick_and_keeps_it_on_the_shared_schedule(
    rig: RotationRig,
) -> None:
    """The **tick** that shows it comes up to a second after the press; its next change is the first point on
    the schedule after that, not one interval from the press (Cameron's ruling on vjs.18)."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    rig.library.clock.advance(_seconds_to_grid(rig) - 9)

    _press_next(rig)
    rig.library.clock.advance(0.5)
    _tick(rig)
    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002"]

    _to_grid(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002", "wp0003"]


def test_next_passes_over_a_favourite_whose_file_is_missing(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    _favourite(rig, "wp0002", on_disk=False)
    _favourite(rig, "wp0003")
    _tick(rig)

    _press_next(rig)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0003"]


def test_next_while_paused_moves_every_display_on_and_stays_paused(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _pause(rig)

    _press_next(rig)
    _tick(rig)
    for _ in range(3):
        _next_interval(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002"]


def test_a_next_that_lands_in_the_middle_of_a_tick_is_not_overwritten_by_it(rig: RotationRig) -> None:
    """The **tick** reads each row, shows, then writes its next change: a Next pressed between must keep its
    own (vjs.19). Each **Display** then moves on again at the following **tick**, once for the schedule and
    once for the press, and is back on the shared schedule after."""
    _favourite(rig, "wp0001", "wp0002", "wp0003", "wp0004")
    _tick(rig)

    rig.desktop.while_showing = lambda: _press_next(rig)
    rig.library.clock.advance(_seconds_to_grid(rig) + 0.5)
    _tick(rig)
    rig.library.clock.advance(0.5)
    _tick(rig)
    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002", "wp0003"]

    rig.library.clock.advance(_seconds_to_grid(rig) - 1)
    _tick(rig)
    assert _shown(rig, LEFT) == ["wp0001", "wp0002", "wp0003"], "nothing more until the schedule"
    _to_grid(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002", "wp0003", "wp0004"]


MIDDLE = Display(r"\\?\DISPLAY#MIDDLE", x=1920, y=0, width=2560, height=1440)


def test_linked_displays_take_the_linked_interval(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    rig.save(rotation_interval="10")
    _tick(rig)
    _to_minute(rig)

    assert _changes_over(rig, 30, LEFT, RIGHT) == {
        10: ["LEFT", "RIGHT"],
        20: ["LEFT", "RIGHT"],
        30: ["LEFT", "RIGHT"],
    }


def test_unlinked_displays_on_10_s_30_s_and_1_min_all_change_together_once_a_minute(rig: RotationRig) -> None:
    """Each runs its own interval on the one shared tick, and the faster change in between (vjs.18)."""
    rig.desktop.attached.append(MIDDLE)
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)
    _own_interval(rig, LEFT, 10)
    _own_interval(rig, MIDDLE, 30)
    _own_interval(rig, RIGHT, 60)
    _to_minute(rig)
    _to_minute(rig)

    assert _changes_over(rig, 60, LEFT, MIDDLE, RIGHT) == {
        10: ["LEFT"],
        20: ["LEFT"],
        30: ["LEFT", "MIDDLE"],
        40: ["LEFT"],
        50: ["LEFT"],
        60: ["LEFT", "MIDDLE", "RIGHT"],
    }


def test_unlinking_copies_the_linked_settings_into_each_display_and_changes_nothing_on_screen(
    rig: RotationRig,
) -> None:
    """After the switch each **Display** keeps the interval it had, whatever the linked one becomes."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    rig.save(rotation_interval="10")
    _tick(rig)
    _to_minute(rig)
    shown = len(rig.desktop.shown)

    _unlink(rig)
    _tick(rig)
    assert len(rig.desktop.shown) == shown, "unlinking shows nothing"
    rig.save(rotation_interval="60")

    assert _changes_over(rig, 20, LEFT, RIGHT) == {10: ["LEFT", "RIGHT"], 20: ["LEFT", "RIGHT"]}
    assert [row.interval for row in rotation.displays(rig.library.connection)] == [10, 10]


def test_relinking_puts_each_display_back_on_the_linked_settings(rig: RotationRig) -> None:
    """Its own settings go; one paused on its own while the linked settings run is given a schedule."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)
    _own_interval(rig, LEFT, 10)
    _press(rig, "pause", LEFT)
    rig.save(rotation_interval="10")

    _link(rig)
    _to_minute(rig)

    assert _changes_over(rig, 20, LEFT, RIGHT) == {10: ["LEFT", "RIGHT"], 20: ["LEFT", "RIGHT"]}
    assert [(row.linked, row.interval, row.paused) for row in rotation.displays(rig.library.connection)] == [
        (True, None, None),
        (True, None, None),
    ]


def test_relinking_while_the_linked_settings_are_paused_holds_a_display_that_ran_on_its_own(
    rig: RotationRig,
) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)
    rig.save(rotation_paused="on")

    _link(rig)
    for _ in range(3):
        _next_interval(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001"]


def test_next_for_one_display_moves_only_that_display(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)

    _press(rig, "next", LEFT)
    rig.library.clock.advance(0.5)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002"]
    assert _shown(rig, RIGHT) == ["wp0001"]


def test_pause_and_resume_for_one_display_hold_and_restart_only_that_display(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)

    _press(rig, "pause", LEFT)
    _to_grid(rig)
    _to_grid(rig)
    assert _shown(rig, LEFT) == ["wp0001"]
    assert _shown(rig, RIGHT) == ["wp0001", "wp0002", "wp0003"]

    _press(rig, "resume", LEFT)
    _to_grid(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002"]
    assert _shown(rig, RIGHT) == ["wp0001", "wp0002", "wp0003", "wp0001"]


def test_controls_for_one_display_leave_a_linked_display_alone(rig: RotationRig) -> None:
    """A linked **Display** moves with the controls for all; the page offers it no controls of its own."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)

    _press(rig, "pause", LEFT)
    _press(rig, "next", RIGHT)
    _tick(rig)
    _to_grid(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002"]


def test_pause_and_resume_for_all_reach_unlinked_displays(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)
    _own_interval(rig, LEFT, 10)

    _pause(rig)
    for _ in range(3):
        _next_interval(rig)
    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001"]

    _resume(rig)
    _to_grid(rig)

    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0001", "wp0002"]


def test_a_display_back_after_absence_keeps_its_own_settings_and_rejoins_the_schedule(
    rig: RotationRig,
) -> None:
    """A docked laptop's monitor: its row survived, so it comes back unlinked on 10 s, changes on its first
    tick back, and then on the 10 s schedule."""
    _favourite(rig, "wp0001", "wp0002", "wp0003", "wp0004")
    _tick(rig)
    _unlink(rig)
    _own_interval(rig, LEFT, 10)
    rig.desktop.attached.remove(LEFT)
    for _ in range(4):
        _next_interval(rig)

    rig.desktop.attached.append(LEFT)
    rig.library.clock.advance(_seconds_to_grid(rig, 10) - 5)
    _tick(rig)
    assert _shown(rig, LEFT) == ["wp0001", "wp0002"]

    assert _changes_over(rig, 10, LEFT) == {5: ["LEFT"]}
    assert [(row.linked, row.interval) for row in rotation.displays(rig.library.connection)] == [
        (False, 10),
        (False, 30),
    ]


def test_a_display_seen_for_the_first_time_takes_the_linked_settings_while_the_others_are_unlinked(
    rig: RotationRig,
) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)
    rig.save(rotation_interval="10")

    rig.desktop.attached.append(MIDDLE)
    _to_minute(rig)

    assert _changes_over(rig, 30, LEFT, MIDDLE, RIGHT) == {
        10: ["MIDDLE"],
        20: ["MIDDLE"],
        30: ["LEFT", "MIDDLE", "RIGHT"],
    }
    assert [row.linked for row in rotation.displays(rig.library.connection)] == [False, False, True]


def test_an_unlinked_display_refuses_an_interval_off_the_list_and_keeps_its_own(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)
    _unlink(rig)

    with storage.write(rig.library.connection) as write:
        refused = rig.rotation.save_display(
            write, LEFT.id, mode="date_added", interval="15", match="at_least"
        )

    assert refused == settings.SettingsRefused(
        reason=settings.SettingsRefused.Reason.NOT_A_CHOICE, field="rotation_interval"
    )
    assert [row.interval for row in rotation.displays(rig.library.connection)] == [INTERVAL, INTERVAL]


def _matches(rig: RotationRig) -> list[tuple[bool, Match | None]]:
    """Each remembered **Display**'s linked and own **Match**, in `displays` order."""
    return [(row.linked, row.match) for row in rotation.displays(rig.library.connection)]


def test_unlinking_copies_the_linked_match_and_linking_clears_it(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)
    rig.save(rotation_match="same_ratio")

    _press(rig, "unlink", LEFT)
    assert _matches(rig) == [(False, Match.SAME_RATIO), (True, None)]
    _unlink(rig)
    assert _matches(rig) == [(False, Match.SAME_RATIO), (False, Match.SAME_RATIO)]

    _press(rig, "link", LEFT)
    assert _matches(rig) == [(True, None), (False, Match.SAME_RATIO)]
    _link(rig)
    assert _matches(rig) == [(True, None), (True, None)]


def test_an_unlinked_display_saves_its_own_match_and_refuses_one_off_the_list(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)
    _unlink(rig)

    with storage.write(rig.library.connection) as write:
        saved = rig.rotation.save_display(
            write, LEFT.id, mode="date_added", interval=str(INTERVAL), match="any_shape"
        )
        refused = rig.rotation.save_display(
            write, RIGHT.id, mode="date_added", interval=str(INTERVAL), match="squarish"
        )

    assert saved is None
    assert refused == settings.SettingsRefused(
        reason=settings.SettingsRefused.Reason.NOT_A_CHOICE, field="rotation_match"
    )
    assert _matches(rig) == [(False, Match.ANY_SHAPE), (False, Match.AT_LEAST)]


PORTRAIT = Display(r"\\?\DISPLAY#PORTRAIT", x=1920, y=0, width=1080, height=1920)


def _portraits(rig: RotationRig, *wallpaper_ids: str) -> None:
    """Admit 2160x3840 **Wallpapers**, under a portrait **Shape** added to the default one: the default
    refuses them at admission. Every other **Wallpaper** in the rig is 3840x2160."""
    portrait_too = (*settings.DEFAULT_SHAPES, Shape(ratios=("9x16",), min_width=1080, min_height=1920))
    with storage.write(rig.library.connection) as write:
        assert isinstance(settings.update(write, shapes=portrait_too), settings.Settings)
    rig.library.admit(tuple(wallpaper(each, width=2160, height=3840) for each in wallpaper_ids))


def _own_match(rig: RotationRig, display: Display, match: Match) -> None:
    """An unlinked **Display**'s own **Match**, saved as the page posts it."""
    with storage.write(rig.library.connection) as write:
        saved = rig.rotation.save_display(
            write, display.id, mode="date_added", interval=str(INTERVAL), match=match.value
        )
        assert saved is None


def test_a_portrait_and_a_landscape_display_walk_different_rings_each_wrapping_in_date_added(
    rig: RotationRig,
) -> None:
    """The default **Match**, same ratio and at least as large, filters each **Display**'s **Favourites**
    before its ring: the two rings interleave in date added, and neither shows the other's."""
    rig.desktop.attached[:] = [LEFT, PORTRAIT]
    _portraits(rig, "pt0001", "pt0002")
    _favourite(rig, "wp0002", "pt0002", "wp0001", "pt0001")

    _tick(rig)
    _next_interval(rig)
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0002", "wp0001", "wp0002"]
    assert _shown(rig, PORTRAIT) == ["pt0002", "pt0001", "pt0002"]


def test_an_unlinked_display_walks_by_its_own_match_and_the_linked_ones_by_the_linked_match(
    rig: RotationRig,
) -> None:
    rig.desktop.attached[:] = [LEFT, PORTRAIT]
    _tick(rig)  # remembers both, with nothing to show yet
    _portraits(rig, "pt0001")
    _favourite(rig, "wp0001", "pt0001")
    rig.save(rotation_match="any_shape")
    _press(rig, "unlink", PORTRAIT)
    _own_match(rig, PORTRAIT, Match.AT_LEAST)

    _tick(rig)
    _next_interval(rig)
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "pt0001", "wp0001"]
    assert _shown(rig, PORTRAIT) == ["pt0001", "pt0001", "pt0001"]


def test_a_picture_that_stops_matching_is_put_back_for_the_walk_which_carries_on_from_it(
    rig: RotationRig,
) -> None:
    """Not back to the oldest: on from where the portrait picture sat, though the **Match** now leaves it
    out of a landscape **Display**'s ring."""
    rig.desktop.attached[:] = [LEFT]
    _portraits(rig, "pt0001")
    _favourite(rig, "wp0001", "pt0001", "wp0002")
    rig.save(rotation_match="any_shape")
    _tick(rig)
    _next_interval(rig)

    rig.save(rotation_match="at_least")
    _next_interval(rig)
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "pt0001", "wp0002", "wp0001"]


def test_the_fit_mode_is_never_set_while_nothing_is_shown_and_is_set_before_the_first_show(
    rig: RotationRig,
) -> None:
    """The desktop stays exactly as it was until wallpapi shows a **Favourite** (ADR 0037)."""
    _tick(rig)
    _favourite(rig, "wp0001", on_disk=False)
    _next_interval(rig)
    assert rig.desktop.fit_modes == []

    _favourite(rig, "wp0002")
    _tick(rig)

    assert rig.desktop.fit_modes == [FitMode.FILL]
    assert _shown(rig, LEFT) == _shown(rig, RIGHT) == ["wp0002"]


def test_a_changed_fit_mode_is_set_on_the_next_tick_with_nothing_due_and_not_again_while_unchanged(
    rig: RotationRig,
) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)

    rig.save(fit_mode="fit")
    rig.library.clock.advance(1)
    _tick(rig)
    rig.library.clock.advance(1)
    _tick(rig)
    set_with_nothing_due = list(rig.desktop.fit_modes)
    _next_interval(rig)

    assert set_with_nothing_due == [FitMode.FILL, FitMode.FIT]
    assert rig.desktop.fit_modes == [FitMode.FILL, FitMode.FIT]
    assert _shown(rig, LEFT) == ["wp0001", "wp0001"]


def test_the_fit_mode_is_set_again_when_rotation_is_turned_back_on(rig: RotationRig) -> None:
    """Rotation off forgets it, so anything that changed it meanwhile is put right."""
    _favourite(rig, "wp0001")
    _tick(rig)

    rig.save(rotation="off")
    _tick(rig)
    rig.save(rotation="on")
    rig.library.clock.advance(1)
    _tick(rig)

    assert rig.desktop.fit_modes == [FitMode.FILL, FitMode.FILL]


def test_a_refused_fit_mode_is_tried_again_on_the_next_tick_and_the_show_still_happens(
    rig: RotationRig,
) -> None:
    _favourite(rig, "wp0001")
    rig.desktop.fit_mode_refused = True
    _tick(rig)
    assert (rig.desktop.fit_modes, _shown(rig, LEFT)) == ([], ["wp0001"])

    rig.desktop.fit_mode_refused = False
    rig.library.clock.advance(1)
    _tick(rig)

    assert rig.desktop.fit_modes == [FitMode.FILL]


def _show_on(rig: RotationRig, display: Display, wallpaper_id: str) -> rotation.ShowRefused | None:
    """Show on Display, as the workflow does."""
    with storage.write(rig.library.connection) as write:
        return rig.rotation.show_on_display(write, display.id, wallpaper_id)


def test_show_on_display_sets_it_static_and_the_next_tick_shows_that_favourite(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)

    assert _show_on(rig, LEFT, "wp0003") is None
    rig.library.clock.advance(1)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0003"]
    assert [(row.linked, row.mode) for row in rotation.displays(rig.library.connection)] == [
        (False, Mode.STATIC),
        (True, None),
    ]


def test_show_on_a_linked_display_unlinks_it_alone_and_the_others_carry_on(rig: RotationRig) -> None:
    """The others stay on the **Linked settings**, and move with them; the static one keeps a copy of the
    linked interval for when it leaves static."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _show_on(rig, LEFT, "wp0003")
    rig.library.clock.advance(1)
    _tick(rig)

    rig.save(rotation_interval="10")
    _to_minute(rig)

    assert _changes_over(rig, 20, LEFT, RIGHT) == {10: ["RIGHT"], 20: ["RIGHT"]}
    assert [(row.linked, row.interval) for row in rotation.displays(rig.library.connection)] == [
        (False, INTERVAL),
        (True, None),
    ]


def test_a_static_display_never_advances(rig: RotationRig) -> None:
    """Not on its schedule, not for Next for all, not for a Pause and Resume for all."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _show_on(rig, LEFT, "wp0002")
    _tick(rig)

    for _ in range(4):
        _next_interval(rig)
    _press_next(rig)
    _tick(rig)
    _pause(rig)
    _resume(rig)
    for _ in range(2):
        _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002"]
    assert len(_shown(rig, RIGHT)) == 8


def test_show_on_display_refuses_what_is_not_a_favourite_and_writes_nothing(rig: RotationRig) -> None:
    _favourite(rig, "wp0001")
    rig.judge(Verdict.LIKE, "wp0002")
    _tick(rig)

    assert _show_on(rig, LEFT, "wp0002") == rotation.ShowRefused.NOT_A_FAVOURITE
    assert _show_on(rig, MIDDLE, "wp0001") == rotation.ShowRefused.NOT_A_DISPLAY
    assert [row.linked for row in rotation.displays(rig.library.connection)] == [True, True]


def test_show_on_display_refuses_a_favourite_that_does_not_suit_the_display_by_the_match_in_force(
    rig: RotationRig,
) -> None:
    """The **Match** in force: the linked one for a linked **Display**, its own once unlinked. A refusal
    writes nothing, so the **Display** stays linked and walking (ADR 0037)."""
    _portraits(rig, "pt0001")
    _favourite(rig, "wp0001", "pt0001")
    _tick(rig)

    refused = _show_on(rig, LEFT, "pt0001")
    rows = [(row.linked, row.mode) for row in rotation.displays(rig.library.connection)]
    _press(rig, "unlink", RIGHT)
    _own_match(rig, RIGHT, Match.ANY_SHAPE)

    assert refused == rotation.ShowRefused.DOES_NOT_SUIT
    assert rows == [(True, None), (True, None)]
    assert _show_on(rig, LEFT, "wp0001") is None
    assert _show_on(rig, RIGHT, "pt0001") is None


def test_a_static_display_shows_its_favourite_after_it_stops_suiting_it(rig: RotationRig) -> None:
    """Whether it suits was checked when it was chosen (ADR 0037): the monitor turned to portrait between
    Show on and the **tick** leaves the **tick** showing it, and the map gives no reason against it."""
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)

    assert _show_on(rig, LEFT, "wp0002") is None
    rig.desktop.attached[0] = Display(LEFT.id, x=LEFT.x, y=LEFT.y, width=1080, height=1920)
    rig.library.clock.advance(1)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002"]
    left = _map(rig)[LEFT.id]
    assert (left.row.width, left.row.height, left.showing, left.unavailable) == (1080, 1920, "wp0002", None)


def test_static_on_a_favourite_whose_file_is_missing_keeps_what_it_shows_until_the_file_is_there(
    rig: RotationRig,
) -> None:
    """It looks again on the shared schedule, as a rotating **Display** with nothing available does."""
    _favourite(rig, "wp0001")
    _favourite(rig, "wp0002", on_disk=False)
    _tick(rig)
    _show_on(rig, LEFT, "wp0002")
    _tick(rig)
    _next_interval(rig)
    assert _shown(rig, LEFT) == ["wp0001"]

    for written in rig.writer.written:
        written.destination.parent.mkdir(parents=True, exist_ok=True)
        written.destination.write_bytes(b"jpeg")
    _next_interval(rig)
    _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002"]


def test_static_on_a_picture_overturned_in_history_keeps_what_it_shows(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)
    _show_on(rig, LEFT, "wp0002")
    rig.judge(Verdict.BAN, "wp0002")
    _tick(rig)

    for _ in range(3):
        _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0001"]


def test_show_on_an_absent_display_shows_on_its_first_tick_back(rig: RotationRig) -> None:
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    rig.desktop.attached.remove(LEFT)

    _show_on(rig, LEFT, "wp0003")
    _next_interval(rig)
    assert _shown(rig, LEFT) == ["wp0001"]
    rig.desktop.attached.append(LEFT)
    rig.library.clock.advance(1)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0003"]


def test_show_on_display_that_lands_in_the_middle_of_a_tick_shows_on_the_next(rig: RotationRig) -> None:
    """The **tick** that read the row as rotating writes what it showed, and keeps the static row's due
    moment (vjs.19), so the following **tick** shows the chosen **Favourite**. The Show lands a moment after
    the grid point, as a real clock's would, so its due moment is not the text the **tick** read."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)

    rig.desktop.while_showing = lambda: (rig.library.clock.advance(0.25), _show_on(rig, LEFT, "wp0003"))
    _to_grid(rig)
    rig.library.clock.advance(0.5)
    _tick(rig)

    assert _shown(rig, LEFT) == ["wp0001", "wp0002", "wp0003"]


@pytest.mark.parametrize("leave", ["link", "mode"])
def test_a_static_display_left_in_the_middle_of_its_first_tick_walks_on(rig: RotationRig, leave: str) -> None:
    """A **Display** that has shown nothing is made static, and a Link or a rotating **mode** lands while the
    **tick** shows it its **Favourite**. The **tick**'s write reads the row as it stands then, no longer
    static, and gives it the next point on the shared schedule, so it walks on rather than stopping there."""
    _favourite(rig, "wp0001", on_disk=False)
    _tick(rig)
    _favourite(rig, "wp0002", "wp0003")
    _show_on(rig, LEFT, "wp0002")

    if leave == "link":
        rig.desktop.while_showing = lambda: _press(rig, "link", LEFT)
    else:
        rig.desktop.while_showing = lambda: _own_interval(rig, LEFT, INTERVAL)
    _tick(rig)
    for _ in range(4):
        _next_interval(rig)

    assert _shown(rig, LEFT) == ["wp0002", "wp0003", "wp0002", "wp0003", "wp0002"]
    assert rotation.displays(rig.library.connection)[0].mode != Mode.STATIC


def test_unlink_for_one_display_copies_the_linked_settings_into_it_alone(rig: RotationRig) -> None:
    """Nothing changes on screen; the others stay linked and follow a new linked interval, it keeps its copy
    (vjs.3 review note 8: a new monitor gets settings of its own without relinking the rest)."""
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    rig.save(rotation_interval="10")
    _tick(rig)
    _to_minute(rig)
    shown = len(rig.desktop.shown)

    _press(rig, "unlink", LEFT)
    _tick(rig)
    assert len(rig.desktop.shown) == shown, "unlinking shows nothing"
    rig.save(rotation_interval="60")

    # RIGHT's next change stays where the old interval put it, then it is on the minute.
    assert _changes_over(rig, 20, LEFT, RIGHT) == {10: ["LEFT", "RIGHT"], 20: ["LEFT"]}
    assert [(row.linked, row.interval) for row in rotation.displays(rig.library.connection)] == [
        (False, 10),
        (True, None),
    ]


def test_link_for_one_display_puts_it_alone_back_on_the_linked_settings(rig: RotationRig) -> None:
    rig.desktop.attached.append(MIDDLE)
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _unlink(rig)
    _own_interval(rig, LEFT, 10)
    _own_interval(rig, MIDDLE, 10)
    rig.save(rotation_interval="60")

    _press(rig, "link", LEFT)
    _to_minute(rig)
    _to_minute(rig)

    assert _changes_over(rig, 20, LEFT, MIDDLE, RIGHT) == {10: ["MIDDLE"], 20: ["MIDDLE"]}
    assert [row.linked for row in rotation.displays(rig.library.connection)] == [True, False, False]


def _static_on_left(rig: RotationRig) -> None:
    """LEFT static on wp0002 and showing it, RIGHT still linked; the clock on a whole minute."""
    _favourite(rig, "wp0001", "wp0002", "wp0003", "wp0004")
    _tick(rig)
    _show_on(rig, LEFT, "wp0002")
    _to_minute(rig)
    assert _shown(rig, LEFT) == ["wp0001", "wp0002"]


def test_choosing_a_rotating_mode_walks_a_static_display_on_from_its_picture_at_the_next_grid_point(
    rig: RotationRig,
) -> None:
    """Leaving static changes no picture at once: the static one stays until the shared schedule, then the
    walk carries on from where it sits in the ring, on the **Display**'s own interval."""
    _static_on_left(rig)
    rig.library.clock.advance(3)

    _own_interval(rig, LEFT, 10)

    assert _changes_over(rig, 17, LEFT) == {7: ["LEFT"], 17: ["LEFT"]}
    assert _shown(rig, LEFT) == ["wp0001", "wp0002", "wp0003", "wp0004"]
    assert [row.mode for row in rotation.displays(rig.library.connection)] == [Mode.DATE_ADDED, None]


@pytest.mark.parametrize("alone", [True, False], ids=["one", "all"])
def test_linking_a_static_display_puts_it_back_on_the_linked_settings_at_the_next_grid_point(
    rig: RotationRig, alone: bool
) -> None:
    _static_on_left(rig)
    rig.library.clock.advance(3)

    if alone:
        _press(rig, "link", LEFT)
    else:
        _link(rig)

    assert _changes_over(rig, INTERVAL, LEFT, RIGHT) == {INTERVAL - 3: ["LEFT", "RIGHT"]}
    assert _shown(rig, LEFT)[-1] == "wp0003"
    assert [(row.linked, row.mode) for row in rotation.displays(rig.library.connection)] == [
        (True, None),
        (True, None),
    ]


def _map(rig: RotationRig) -> dict[str, rotation.DisplayState]:
    """The Display map, by **Display** id."""
    return {state.row.id: state for state in rig.rotation.display_map(rig.library.connection)}


def test_the_map_shows_what_each_display_shows_and_what_the_next_tick_shows_and_when(
    rig: RotationRig,
) -> None:
    """Up next is the walk the **tick** makes, passing over a missing file; when is the shared schedule."""
    _favourite(rig, "wp0001")
    _favourite(rig, "wp0002", on_disk=False)
    _favourite(rig, "wp0003")
    _tick(rig)
    grid = rig.library.clock.now() + dt.timedelta(seconds=_seconds_to_grid(rig))

    left = _map(rig)[LEFT.id]

    assert (left.showing, left.up_next, left.next_change_at, left.unavailable) == (
        "wp0001",
        "wp0003",
        grid,
        None,
    )
    _to_grid(rig)
    assert _shown(rig, LEFT)[-1] == "wp0003"


def test_the_map_gives_a_static_a_paused_and_a_linked_paused_display_no_next_change(rig: RotationRig) -> None:
    rig.desktop.attached.append(MIDDLE)
    _favourite(rig, "wp0001", "wp0002", "wp0003")
    _tick(rig)
    _show_on(rig, LEFT, "wp0003")
    _press(rig, "unlink", MIDDLE)
    _press(rig, "pause", MIDDLE)
    _tick(rig)
    with storage.write(rig.library.connection) as write:
        assert isinstance(settings.update(write, rotation_paused="on"), settings.Settings)

    states = _map(rig)

    assert [
        (states[each.id].up_next, states[each.id].next_change_at, states[each.id].paused)
        for each in (LEFT, MIDDLE, RIGHT)
    ] == [
        (None, None, False),
        ("wp0002", None, True),
        ("wp0002", None, True),
    ]


@pytest.mark.parametrize("linked", [True, False], ids=["linked", "unlinked"])
def test_the_map_says_a_display_that_shows_nothing_yet_shows_its_first_picture_now_even_while_paused(
    rig: RotationRig, linked: bool
) -> None:
    """Paused holds a picture shown; one that shows nothing yet is due at every **tick**, so the next one
    shows its first picture, paused or not."""
    _favourite(rig, "wp0001", on_disk=False)
    _tick(rig)
    if not linked:
        _unlink(rig)
    _pause(rig)
    _favourite(rig, "wp0002")

    left = _map(rig)[LEFT.id]

    assert (left.showing, left.up_next, left.next_change_at, left.paused) == (
        None,
        "wp0002",
        rig.library.clock.now(),
        True,
    )
    _tick(rig)
    assert _shown(rig, LEFT) == ["wp0002"]


def test_the_map_still_says_what_each_display_shows_and_up_next_while_rotation_is_off(
    rig: RotationRig,
) -> None:
    """Nothing moves while rotation is off, so up next has no time; what it shows and what comes next are
    still read from the rows and the **Favourites**."""
    _favourite(rig, "wp0001", "wp0002")
    _tick(rig)
    rig.save(rotation="off")

    left = _map(rig)[LEFT.id]

    assert (left.showing, left.up_next, left.next_change_at) == ("wp0001", "wp0002", None)


def _nothing_left(rig: RotationRig) -> None:
    rig.judge(Verdict.LIKE, "wp0001")


def _file_gone(rig: RotationRig) -> None:
    for written in rig.writer.written:
        written.destination.unlink(missing_ok=True)


@pytest.mark.parametrize(
    ("static", "change", "unavailable"),
    [
        pytest.param(False, _nothing_left, rotation.Unavailable.NO_FAVOURITES, id="no favourites"),
        pytest.param(False, _file_gone, rotation.Unavailable.NOT_IN_LIBRARY, id="no files"),
        pytest.param(
            True, _nothing_left, rotation.Unavailable.STATIC_NOT_A_FAVOURITE, id="static overturned"
        ),
        pytest.param(True, _file_gone, rotation.Unavailable.STATIC_NOT_IN_LIBRARY, id="static file missing"),
    ],
)
def test_the_map_says_why_a_display_has_nothing_available(
    rig: RotationRig, static: bool, change: Callable[[RotationRig], None], unavailable: rotation.Unavailable
) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)
    if static:
        _show_on(rig, LEFT, "wp0001")

    change(rig)
    left = _map(rig)[LEFT.id]

    assert (left.showing, left.up_next, left.next_change_at, left.unavailable) == (
        "wp0001",
        None,
        None,
        unavailable,
    )


def test_the_map_says_none_suits_a_display_whose_match_leaves_no_favourite_and_its_up_next_suits(
    rig: RotationRig,
) -> None:
    rig.desktop.attached[:] = [LEFT, PORTRAIT]
    _portraits(rig, "pt0001")
    _favourite(rig, "wp0001")
    _tick(rig)
    before = _map(rig)

    _favourite(rig, "pt0001")
    after = _map(rig)

    assert [(each.up_next, each.unavailable) for each in before.values()] == [
        ("wp0001", None),
        (None, rotation.Unavailable.NONE_SUITS),
    ]
    assert [(each.up_next, each.unavailable) for each in after.values()] == [
        ("wp0001", None),
        ("pt0001", None),
    ]
    portrait = after[PORTRAIT.id]
    assert portrait.match is Match.AT_LEAST
    assert (portrait.suits(2160, 3840), portrait.suits(3840, 2160)) == (True, False)


def test_the_map_marks_a_display_absent_from_the_last_tick_and_none_while_rotation_is_off(
    rig: RotationRig,
) -> None:
    _favourite(rig, "wp0001")
    _tick(rig)
    rig.desktop.attached.remove(LEFT)
    before = {display_id: state.attached for display_id, state in _map(rig).items()}

    _tick(rig)
    after = {display_id: state.attached for display_id, state in _map(rig).items()}
    rig.save(rotation="off")
    _tick(rig)
    off = {display_id: state.attached for display_id, state in _map(rig).items()}

    assert before == {LEFT.id: True, RIGHT.id: True}
    assert after == {LEFT.id: False, RIGHT.id: True}
    assert off == {LEFT.id: None, RIGHT.id: None}, "rotation off asks the Desktop nothing"
