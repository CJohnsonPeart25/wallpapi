"""The rotation: every **Display** walks its **ring** of available **Favourites**, on one shared **tick**.

The rotation loop calls `Rotation.tick` about once a second. A **Display** is due when it is new, shows
nothing yet, or its next change has come; every **Display** due at a **tick** changes on it, together, and
its next change is the next point on one shared schedule, whole intervals from a fixed anchor, so neither a
late **tick**, a late attach nor a Next puts it out of step (ADR 0035).
A **tick** with nothing due asks the **Desktop** for its **Displays** and reads two small tables, and writes
nothing.

The ring is never stored: it is rebuilt from the **Favourites** whenever a **Display** changes, so one added
or overturned joins or leaves it at once. The `displays` row keeps the picture shown and its date added when
it was shown, so a picture that has left the ring is put back in at its old place for the walk, and the walk
carries on from where it sat. A **Favourite** is available when its recorded **Library** file is on the
disk; the walk passes over one that is not, and a **Display** with nothing available keeps what it shows.
One that has never shown anything stays due every **tick**, so a first **Favourite** starts it at once.

**Next**, **Pause** and Resume act on every **Display** by writing its row, on the caller's write handle:
Next makes each due at that moment, Pause clears each next change, Resume puts each back on the shared
schedule. Only
the rotation's thread calls the **Desktop**, so Next shows on the following **tick**, within a second, and
a web request never makes a COM call. The **tick** reads `rotation_paused` again inside its write, so a
Pause that lands while it is showing is not undone by a next change it worked out before.

Every **Display** uses the one set of rotation settings and walks date added; it records nothing in the
**Evidence log**. Only this module reads or writes `displays`, in a short write of its own or the
caller's (ADR 0033).
"""

from __future__ import annotations

import datetime as dt
import sqlite3
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from wallpapi import library, settings, storage
from wallpapi.desktop import Desktop, DesktopError, Display
from wallpapi.library import FavouriteFile
from wallpapi.taste.clock import Clock, iso_utc
from wallpapi.taste.ring import Added, date_added, onward

THREAD_NAME = "wallpapi-rotation"

TICK_SECONDS = 1.0
"""How often the loop wakes. The shortest interval is ten seconds, so a change is at most this late."""

JOIN_TIMEOUT = 5.0
"""Seconds. A **tick** makes no network call, only a few **Desktop** calls, so shutdown waits one tick at
most (invariant 12)."""


@dataclass(frozen=True, slots=True)
class _Held:
    """A **Display**'s row: what it shows, with that picture's date added when it was shown, and when its next
    change is due. `stored_next` is that next change as the row held it when read, for the **tick**'s write to
    tell whether a request has moved it since (vjs.19); a row the **tick** works out has none."""

    current: Added | None
    next_change_at: dt.datetime | None
    stored_next: str | None = None

    def due(self, now: dt.datetime) -> bool:
        if self.current is None:
            return True
        return self.next_change_at is not None and self.next_change_at <= now


_NEW = _Held(current=None, next_change_at=None)


class Rotation:
    """Shows each due **Display** its next available **Favourite**, through the **Desktop**."""

    def __init__(self, desktop: Desktop, clock: Clock) -> None:
        self._desktop = desktop
        self._clock = clock

    def tick(self, connection: sqlite3.Connection) -> None:
        """Change every **Display** that is due, together. Never raises for a **Desktop** refusal: that
        **Display** keeps its row as it was and is tried again on the next **tick**."""
        now = self._clock.now()
        with storage.read(connection):
            chosen = settings.get(connection)
            if not chosen.rotation:
                return
            held = _held(connection)
        try:
            attached = self._desktop.displays()
        except DesktopError:
            return
        due = [display for display in attached if held.get(display.id, _NEW).due(now)]
        if not due:
            return
        favourites = library.favourite_files(connection, chosen.library_path)
        interval = dt.timedelta(seconds=chosen.rotation_interval)
        changed: dict[str, _Held] = {}
        for display in due:
            was = held.get(display.id, _NEW)
            picked = _next_available(favourites, was.current)
            if picked is None:
                # Nothing to show: keep what is shown, and look again an interval on. A **Display** that
                # never showed anything stays due, so a first **Favourite** shows at once.
                if was.current is not None:
                    changed[display.id] = _Held(was.current, _following(now, interval))
                continue
            assert picked.path is not None
            try:
                self._desktop.show(display.id, picked.path)
            except DesktopError:
                continue
            shown = Added(picked.wallpaper_id, picked.added_at)
            changed[display.id] = _Held(shown, _following(now, interval))
        with storage.write(connection) as write:
            # Read again inside the write: a Pause that landed while this tick was showing still holds, and so
            # does a Display that was new when read.
            if settings.get(write).rotation_paused:
                changed = {key: _Held(row.current, None) for key, row in changed.items()}
            _record(write, attached, held, changed, now)

    def next_all(self, write: sqlite3.Connection) -> None:
        """Make every **Display** due now. The **tick** shows each its next available picture within a
        second, and its next change is the next point on the shared schedule, however soon (ADR 0035). Only
        the rotation's thread calls the **Desktop**. A paused **Display** moves on and stays paused."""
        write.execute(
            "UPDATE displays SET next_change_at = ? WHERE current_wallpaper_id IS NOT NULL",
            (iso_utc(self._clock.now()),),
        )

    def pause_all(self, write: sqlite3.Connection) -> None:
        """Hold every **Display**'s picture: none has a next change. The caller stores `rotation_paused` in
        the same write, so a **Display** that changes while paused gets no next change either."""
        write.execute("UPDATE displays SET next_change_at = NULL")

    def resume_all(self, write: sqlite3.Connection) -> None:
        """Put every **Display** back on the shared schedule: its next change is the next point on it after
        this moment (ADR 0035). One that shows nothing yet stays due. The caller clears `rotation_paused` in
        the same write."""
        interval = dt.timedelta(seconds=settings.get(write).rotation_interval)
        write.execute(
            "UPDATE displays SET next_change_at = ? WHERE current_wallpaper_id IS NOT NULL",
            (iso_utc(_following(self._clock.now(), interval)),),
        )


def _held(connection: sqlite3.Connection) -> dict[str, _Held]:
    return {
        str(row["id"]): _Held(
            current=None
            if row["current_wallpaper_id"] is None
            else Added(str(row["current_wallpaper_id"]), _moment(row["current_added_at"])),
            next_change_at=None if row["next_change_at"] is None else _moment(row["next_change_at"]),
            stored_next=None if row["next_change_at"] is None else str(row["next_change_at"]),
        )
        for row in connection.execute(
            "SELECT id, current_wallpaper_id, current_added_at, next_change_at FROM displays"
        )
    }


def _next_available(favourites: Sequence[FavouriteFile], current: Added | None) -> FavouriteFile | None:
    """The first available **Favourite** one way round the date added ring from `current`, which is put back
    in at its own date added if it has left the ring. A file is looked for only as the walk reaches it."""
    by_id = {each.wallpaper_id: each for each in favourites}
    members = [Added(each.wallpaper_id, each.added_at) for each in favourites]
    if current is not None and current.item not in by_id:
        members.append(current)
    for item in onward(date_added(members), None if current is None else current.item):
        candidate = by_id.get(item)
        if candidate is not None and candidate.path is not None and library.on_disk(candidate.path):
            return candidate
    return None


_ANCHOR = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)
"""Where every **Display**'s schedule is counted from: the Unix epoch, in UTC (ADR 0035). Each listed interval
divides a day and the next one up, so **Displays** on any two meet whenever the longer falls due, and all meet
at midnight UTC. Local midnight would move with daylight saving and break the whole intervals."""


def _following(now: dt.datetime, interval: dt.timedelta) -> dt.datetime:
    """The first moment after `now` that is whole intervals from the anchor: the shared schedule. The same
    for a change that was due, a late **tick**, a first picture, Next and Resume, so every **Display** on one
    interval changes on the same **tick** however it got there (ADR 0035)."""
    return _ANCHOR + interval * ((now - _ANCHOR) // interval + 1)


def _record(
    write: sqlite3.Connection,
    attached: Sequence[Display],
    held: dict[str, _Held],
    changed: dict[str, _Held],
    now: dt.datetime,
) -> None:
    """Every attached **Display**'s position, size and last seen, and each changed one's picture and next
    change, in the one write. A next change that is no longer what the **tick** read was moved by a request
    while it showed (a Next, a Pause, a Resume), and is kept (vjs.19)."""
    seen = iso_utc(now)
    write.executemany(
        _UPSERT_DISPLAY,
        [(each.id, each.x, each.y, each.width, each.height, seen) for each in attached],
    )
    write.executemany(
        _RECORD_CHANGE,
        [
            (
                None if row.current is None else row.current.item,
                None if row.current is None else iso_utc(row.current.added_at),
                held.get(display_id, _NEW).stored_next,
                None if row.next_change_at is None else iso_utc(row.next_change_at),
                display_id,
            )
            for display_id, row in changed.items()
        ],
    )


_RECORD_CHANGE = """
UPDATE displays SET
    current_wallpaper_id = ?,
    current_added_at = ?,
    next_change_at = CASE WHEN next_change_at IS ? THEN ? ELSE next_change_at END
WHERE id = ?
"""
"""A changed **Display**'s picture, and its next change only if it still holds the stored text the **tick**
read: compare-and-set, so a request committed while the **tick** showed is not overwritten."""


_UPSERT_DISPLAY = """
INSERT INTO displays (id, x, y, width, height, last_seen_at) VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT (id) DO UPDATE SET
    x = excluded.x, y = excluded.y, width = excluded.width, height = excluded.height,
    last_seen_at = excluded.last_seen_at
"""


def _moment(stored: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(stored))


def rotation_loop(
    rotation: Rotation, connect: Callable[[], sqlite3.Connection], stop_event: threading.Event
) -> None:
    """Wait one **tick**, then change whatever is due, until stopped (invariant 12). `connect` gives this
    thread its own connection. Stopping changes nothing: the last wallpapers stay where they are."""
    while not stop_event.wait(TICK_SECONDS):
        rotation.tick(connect())
