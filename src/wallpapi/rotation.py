"""The rotation: every **Display** walks its **ring** of available **Favourites**, on one shared **tick**.

The rotation loop calls `Rotation.tick` about once a second. A **Display** is due when it is new, shows
nothing yet, or its next change has come; every **Display** due at a **tick** changes on it, together, and
its next change is the next point on one shared schedule, whole intervals from a fixed anchor, so neither a
late **tick**, a late attach, a return after absence nor a Next puts it out of step (ADR 0035). A **tick**
with nothing due asks the **Desktop** for its **Displays** and reads two small tables, and writes nothing.

The ring is never stored: it is rebuilt from the **Favourites** whenever a **Display** changes, so one added
or overturned joins or leaves it at once. The `displays` row keeps the picture shown and its date added when
it was shown, so a picture that has left the ring is put back in at its old place for the walk, and the walk
carries on from where it sat. A **Favourite** is available when its recorded **Library** file is on the
disk; the walk passes over one that is not, and a **Display** with nothing available keeps what it shows.
One that has never shown anything stays due every **tick**, so a first **Favourite** starts it at once.

Each **Display**'s **Match** filters the **Favourites** by its size before its ring is built, so a portrait
and a landscape **Display** walk different rings (ADR 0037). A static **Display** shows its chosen
**Favourite** whatever its **Match**: whether it suits was checked when it was chosen. The one fit mode is
set on the **Desktop** only once wallpapi shows something, and again whenever the setting changes or
rotation comes back on, so a desktop wallpapi has never shown on is left exactly as it was.

A **Display** is linked or has settings of its own (ADR 0035). Linked, it uses the **Linked settings**, the
`rotation_mode`, `rotation_interval`, `rotation_paused` and `rotation_match` settings, and its row holds
none of its own. A **Display** seen for the first time is linked. Unlinking copies the **Linked settings**
into each row, so nothing changes on screen; relinking clears them. A **Display** that is not attached is
skipped, and its row, settings and all, waits for it.

**Next**, **Pause** and Resume act by writing rows, on the caller's write handle: for all **Displays**, or
for one unlinked **Display**. Next makes a **Display** due at that moment, Pause clears its next change,
Resume puts it back on the shared schedule. Only the rotation's thread calls the **Desktop**, so Next shows
on the following **tick**, within a second, and a web request never makes a COM call. The **tick**'s write
keeps a next change a request moved while it was showing, and holds every paused **Display**, as the row and
the settings stand inside that write.

It records nothing in the **Evidence log**. Only this module reads or writes `displays`, in a short write of
its own or the caller's (ADR 0033).
"""

from __future__ import annotations

import datetime as dt
import sqlite3
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from wallpapi import evidence_log, library, pool, settings, storage
from wallpapi.desktop import Desktop, DesktopError, Display, FitMode
from wallpapi.library import FavouriteFile
from wallpapi.model import Verdict
from wallpapi.settings import Settings, SettingsRefused
from wallpapi.taste.clock import Clock, iso_utc
from wallpapi.taste.match import Match, suits
from wallpapi.taste.ring import Added, Mode, Shuffle, date_added, onward
from wallpapi.taste.rng import SeededRandom

THREAD_NAME = "wallpapi-rotation"

TICK_SECONDS = 1.0
"""How often the loop wakes. The shortest interval is ten seconds, so a change is at most this late."""

JOIN_TIMEOUT = 5.0
"""Seconds. A **tick** makes no network call, only a few **Desktop** calls, so shutdown waits one tick at
most (invariant 12)."""


@dataclass(frozen=True, slots=True)
class DisplayRow:
    """One remembered **Display**, attached or not, as the Display map lists it: its id, last position and
    pixel size, and whether it is linked. Its own **mode**, interval in seconds, paused and **Match** are
    `None` while it is linked."""

    id: str
    x: int
    y: int
    width: int
    height: int
    linked: bool
    mode: Mode | None
    interval: int | None
    paused: bool | None
    match: Match | None = None


_UNSHUFFLED = Shuffle(seed=0, steps=0)
"""A row that has never been given a seed: seed 0, and a fresh **lap** from it."""


@dataclass(frozen=True, slots=True)
class _Held:
    """A **Display**'s row as the **tick** reads it: what it shows, with that picture's date added when it was
    shown, when its next change is due, its own interval, **Match** and **mode** (`None` while linked), and
    where it is in random. `stored_next` is that next change as the row held it when read, for the **tick**'s
    write to tell whether a request has moved it since (vjs.19); a row the **tick** works out has none."""

    current: Added | None
    next_change_at: dt.datetime | None
    stored_next: str | None = None
    own_interval: int | None = None
    static: str | None = None
    own_match: Match | None = None
    own_mode: Mode | None = None
    shuffle: Shuffle = _UNSHUFFLED

    def due(self, now: dt.datetime) -> bool:
        if self.current is None:
            return True
        return self.next_change_at is not None and self.next_change_at <= now


_NEW = _Held(current=None, next_change_at=None)


class ShowRefused(StrEnum):
    """Why Show on Display wrote nothing."""

    NOT_A_FAVOURITE = "not_a_favourite"
    """The picture does not stand at **Favourite**: a page left open while **History** overturned it."""

    NOT_A_DISPLAY = "not_a_display"
    """No **Display** by that id has ever been seen."""

    DOES_NOT_SUIT = "does_not_suit"
    """The **Favourite** does not suit the **Display** under the **Match** in force: a page left open while
    the **Match** changed (ADR 0037)."""


class Unavailable(StrEnum):
    """Why a **Display** has nothing available to show next, as the Library page says it: worked out on read,
    never stored. A **Display** with nothing available keeps what it shows."""

    NO_FAVOURITES = "no_favourites"
    """Nothing stands at **Favourite**."""

    NONE_SUITS = "none_suits"
    """There are **Favourites**, but none suits this **Display** under its **Match**."""

    NOT_IN_LIBRARY = "not_in_library"
    """There are **Favourites**, but no recorded **Library** file of one is on the disk."""

    STATIC_NOT_A_FAVOURITE = "static_not_a_favourite"
    """A static **Display**'s picture no longer stands at **Favourite**."""

    STATIC_NOT_IN_LIBRARY = "static_not_in_library"
    """A static **Display**'s **Favourite** has no recorded **Library** file on the disk."""


@dataclass(frozen=True, slots=True)
class DisplayState:
    """One remembered **Display** on the Display map: its row, whether the last **tick** saw it attached
    (`None` while that is unknown: rotation off, or no **tick** yet), the picture it shows, the picture its
    next change shows and when, why there is none, and whether it is paused, by its own setting or the
    linked one. Up next comes from the walk the **tick** makes, so it is what the next change shows unless
    the **Favourites** change first; nothing of it is stored. `next_change_at` is `None` while rotation is
    off, for a paused **Display** that shows a picture, a static one showing its **Favourite**, and one with
    nothing available. One that shows nothing yet changes at the next **tick**, paused or not, so its next
    change is now. `match` is the **Match** in force, its own or the linked one."""

    row: DisplayRow
    attached: bool | None
    showing: str | None
    up_next: str | None
    next_change_at: dt.datetime | None
    unavailable: Unavailable | None
    paused: bool
    match: Match

    def suits(self, width: int, height: int) -> bool:
        """Whether a picture of `width` by `height` suits this **Display** under its **Match**, as Show on
        Display checks it."""
        return _suits(self.row, self.match, width, height)


class Rotation:
    """Shows each due **Display** its next available **Favourite**, through the **Desktop**."""

    def __init__(self, desktop: Desktop, clock: Clock, random_source: SeededRandom) -> None:
        self._desktop = desktop
        self._clock = clock
        # Where a random **lap**'s seed comes from at a start. Only the rotation's thread draws from it.
        self._random = random_source
        # The ids of the **Displays** the last **tick** saw attached, or `None` while rotation is off, before
        # the first **tick**, or after the **Desktop** refused to list them. Only the rotation's thread asks
        # the **Desktop**, so the Display map reads this instead (ADR 0033, ADR 0036).
        self._attached: frozenset[str] | None = None
        # The fit mode this `Rotation` last set on the **Desktop**, or `None` while rotation is off and before
        # it set one. Only the rotation's thread reads or writes it (ADR 0037).
        self._fit: FitMode | None = None

    def display_map(self, connection: sqlite3.Connection) -> tuple[DisplayState, ...]:
        """Every remembered **Display**, in `displays` order, as the Library page maps it."""
        now = self._clock.now()
        attached = self._attached
        with storage.read(connection):
            chosen = settings.get(connection)
            rows = displays(connection)
            held = _held(connection)
        favourites = library.favourite_files(connection, chosen.library_path)
        return tuple(_state(row, held.get(row.id, _NEW), favourites, now, attached, chosen) for row in rows)

    def tick(self, connection: sqlite3.Connection) -> None:
        """Change every **Display** that is due, together, each to the next available **Favourite** its
        **Match** allows. Set the fit mode when it is not the one last set, once wallpapi shows something:
        some attached **Display** shows a picture, or one is about to (ADR 0037). Never raises for a
        **Desktop** refusal: that **Display** keeps its row as it was, or the fit mode stays unset, and either
        is tried again on the next **tick**."""
        now = self._clock.now()
        with storage.read(connection):
            chosen = settings.get(connection)
            if not chosen.rotation:
                self._attached = None
                self._fit = None
                return
            held = _held(connection)
        try:
            attached = self._desktop.displays()
        except DesktopError:
            self._attached = None
            return
        # Replaced whole, never changed in place: a request thread reads it while this one ticks.
        self._attached = frozenset(display.id for display in attached)
        if any(held.get(display.id, _NEW).current is not None for display in attached):
            self._set_fit(chosen.fit_mode)
        due = [display for display in attached if held.get(display.id, _NEW).due(now)]
        if not due:
            return
        favourites = library.favourite_files(connection, chosen.library_path)
        changed: dict[str, _Held] = {}
        for display in due:
            was = held.get(display.id, _NEW)
            interval = dt.timedelta(seconds=was.own_interval or chosen.rotation_interval)
            if was.static is None:
                match = was.own_match or chosen.rotation_match
                matching = _matching(favourites, match, width=display.width, height=display.height)
                step = _next_available(was.own_mode or chosen.rotation_mode, matching, was)
            else:
                # Whether it suits was checked when the **Favourite** was chosen for it (ADR 0037).
                favourite = _static_available(favourites, was.static)
                step = None if favourite is None else (favourite, _left_random(was))
            if step is None:
                # Nothing to show: keep what is shown, and look again an interval on. A **Display** that
                # never showed anything stays due, so a first **Favourite** shows at once.
                if was.current is not None:
                    changed[display.id] = _Held(was.current, _following(now, interval), shuffle=was.shuffle)
                continue
            picked, shuffle = step
            assert picked.path is not None
            self._set_fit(chosen.fit_mode)
            try:
                self._desktop.show(display.id, picked.path)
            except DesktopError:
                continue
            # The write leaves a **Display** static on what it now shows no next change: whether it still is
            # static is read there, as the row stands, not from what this **tick** read before showing.
            shown = Added(picked.wallpaper_id, picked.added_at)
            changed[display.id] = _Held(shown, _following(now, interval), shuffle=shuffle)
        with storage.write(connection) as write:
            # Read again inside the write: a Pause that landed while this tick was showing still holds, and
            # so does a Display that was new when read.
            _record(write, attached, held, changed, now, linked_paused=settings.get(write).rotation_paused)

    def _set_fit(self, mode: FitMode) -> None:
        """Set the fit mode on the **Desktop** unless it is the one last set. A refusal leaves the record as
        it was, so the next call tries again."""
        if mode is self._fit:
            return
        try:
            self._desktop.set_fit_mode(mode)
        except DesktopError:
            return
        self._fit = mode

    def next_all(self, write: sqlite3.Connection) -> None:
        """Make every **Display** due now. The **tick** shows each its next available picture within a
        second, and its next change is the next point on the shared schedule, however soon (ADR 0035). Only
        the rotation's thread calls the **Desktop**. A paused **Display** moves on and stays paused."""
        write.execute(
            f"UPDATE displays SET next_change_at = ? WHERE {_MOVABLE}",
            (iso_utc(self._clock.now()),),
        )

    def pause_all(self, write: sqlite3.Connection) -> None:
        """Hold every **Display**'s picture: none has a next change, and each unlinked one is paused. The
        caller stores `rotation_paused` in the same write, which holds the linked ones."""
        write.execute("UPDATE displays SET next_change_at = NULL, paused = CASE WHEN linked = 0 THEN 1 END")

    def resume_all(self, write: sqlite3.Connection) -> None:
        """Put every **Display** back on the shared schedule of its interval: its next change is the next
        point on it after this moment (ADR 0035). One that shows nothing yet stays due. The caller clears
        `rotation_paused` in the same write."""
        linked_interval = settings.get(write).rotation_interval
        now = self._clock.now()
        rows = write.execute(f"SELECT id, interval_seconds FROM displays WHERE {_MOVABLE}").fetchall()
        write.executemany(
            "UPDATE displays SET next_change_at = ? WHERE id = ?",
            [
                (iso_utc(_following(now, dt.timedelta(seconds=row[1] or linked_interval))), row[0])
                for row in rows
            ],
        )
        write.execute("UPDATE displays SET paused = 0 WHERE linked = 0")

    def unlink_all(self, write: sqlite3.Connection) -> None:
        """Give every linked **Display** settings of its own: a copy of the **Linked settings**, its schedule
        left as it is, so nothing on screen changes at the switch."""
        linked = settings.get(write)
        write.execute(_UNLINK, (*_linked_own(linked),))

    def unlink_display(self, write: sqlite3.Connection, display_id: str) -> None:
        """Unlink for one **Display**: a copy of the **Linked settings** in its row alone, as `unlink_all`
        gives every row, so nothing on screen changes and the others stay linked. An unlinked one is left
        alone."""
        linked = settings.get(write)
        write.execute(
            f"{_UNLINK} AND id = ?",
            (*_linked_own(linked), display_id),
        )

    def show_on_display(
        self, write: sqlite3.Connection, display_id: str, wallpaper_id: str
    ) -> ShowRefused | None:
        """Show on Display: the **Display** becomes static on that **Favourite**, unlinked first if it was
        linked so the others carry on, and due now, so the **tick** shows it within a second. Its own interval
        stays for when it leaves static. Not paused: static never advances anyway, and a paused row would
        never look again for a missing file. One not attached shows it on its first **tick** back. A
        **Favourite** that does not suit the **Display** under the **Match** in force is refused, as the page
        does not offer it (ADR 0037)."""
        resolved = evidence_log.resolve(write, [wallpaper_id])[wallpaper_id]
        if resolved.verdict is not Verdict.FAVOURITE:
            return ShowRefused.NOT_A_FAVOURITE
        row = next((each for each in displays(write) if each.id == display_id), None)
        if row is None:
            return ShowRefused.NOT_A_DISPLAY
        picture = pool.wallpapers(write, [wallpaper_id])[wallpaper_id]
        if not _suits(row, _in_force(row, settings.get(write)), picture.width, picture.height):
            return ShowRefused.DOES_NOT_SUIT
        self.unlink_display(write, display_id)
        write.execute(
            "UPDATE displays SET mode = ?, static_wallpaper_id = ?, paused = 0, next_change_at = ? "
            "WHERE id = ?",
            (Mode.STATIC.value, wallpaper_id, iso_utc(self._clock.now()), display_id),
        )
        return None

    def link_all(self, write: sqlite3.Connection) -> None:
        """Put every unlinked **Display** back on the **Linked settings**, its own cleared. Its schedule takes
        the linked paused: held while the **Linked settings** are paused; given one on the shared schedule if
        it was paused on its own or static while they run; otherwise kept, so a different interval applies
        after its next change, as a new interval does."""
        write.execute(_LINK, self._link_values(write))

    def link_display(self, write: sqlite3.Connection, display_id: str) -> None:
        """Link for one **Display**: back on the **Linked settings** as `link_all` puts every row, the others
        left as they are. A static one leaves static. A linked one is left alone."""
        write.execute(f"{_LINK} AND id = ?", (*self._link_values(write), display_id))

    def _link_values(self, write: sqlite3.Connection) -> tuple[int, str]:
        """`_LINK`'s values: whether the **Linked settings** are paused, and the next point on their shared
        schedule, for a row that had no next change of its own."""
        linked = settings.get(write)
        resumed = _following(self._clock.now(), dt.timedelta(seconds=linked.rotation_interval))
        return int(linked.rotation_paused), iso_utc(resumed)

    def save_display(
        self, write: sqlite3.Connection, display_id: str, *, mode: str, interval: str, match: str
    ) -> SettingsRefused | None:
        """An unlinked **Display**'s own **mode**, interval and **Match**, checked by the same rules as the
        linked ones, so the choices and their refusals are one table. A refusal writes nothing; a linked
        **Display** is left alone. Its schedule is left as it is: a new interval applies after its next
        change. A static one leaves static, its picture kept until the next point on the shared schedule of
        its interval, from where the walk carries on (ADR 0036)."""
        chosen_mode = Settings.rotation_mode.parse(mode)
        if isinstance(chosen_mode, SettingsRefused.Reason):
            return SettingsRefused(reason=chosen_mode, field=Settings.rotation_mode.key)
        chosen_interval = Settings.rotation_interval.parse(interval)
        if isinstance(chosen_interval, SettingsRefused.Reason):
            return SettingsRefused(reason=chosen_interval, field=Settings.rotation_interval.key)
        chosen_match = Settings.rotation_match.parse(match)
        if isinstance(chosen_match, SettingsRefused.Reason):
            return SettingsRefused(reason=chosen_match, field=Settings.rotation_match.key)
        resumed = _following(self._clock.now(), dt.timedelta(seconds=chosen_interval))
        write.execute(
            _SAVE_DISPLAY,
            (iso_utc(resumed), chosen_mode.value, chosen_interval, chosen_match.value, display_id),
        )
        return None

    def next_display(self, write: sqlite3.Connection, display_id: str) -> None:
        """Next for one unlinked **Display**, as `next_all` for that one alone. A linked one is left alone:
        it moves with the controls for all."""
        write.execute(
            f"UPDATE displays SET next_change_at = ? WHERE id = ? AND linked = 0 AND {_MOVABLE}",
            (iso_utc(self._clock.now()), display_id),
        )

    def pause_display(self, write: sqlite3.Connection, display_id: str) -> None:
        """Pause for one unlinked **Display**: it holds its picture until Resume. A linked one is left
        alone."""
        write.execute(
            "UPDATE displays SET paused = 1, next_change_at = NULL WHERE id = ? AND linked = 0", (display_id,)
        )

    def resume_display(self, write: sqlite3.Connection, display_id: str) -> None:
        """Resume for one unlinked **Display**: back on the shared schedule of its own interval. A linked one
        is left alone."""
        row = write.execute(
            f"SELECT interval_seconds, current_wallpaper_id FROM displays WHERE id = ? AND linked = 0 "
            f"AND NOT {_SETTLED}",
            (display_id,),
        ).fetchone()
        if row is None:
            return
        interval = dt.timedelta(seconds=row[0] or settings.get(write).rotation_interval)
        resumed = None if row[1] is None else iso_utc(_following(self._clock.now(), interval))
        write.execute(
            "UPDATE displays SET paused = 0, next_change_at = ? WHERE id = ?", (resumed, display_id)
        )


def displays(connection: sqlite3.Connection) -> tuple[DisplayRow, ...]:
    """Every **Display** the rotation remembers, left to right and then top to bottom, as the OS lays them
    out."""
    return tuple(
        DisplayRow(
            id=str(row["id"]),
            x=int(row["x"]),
            y=int(row["y"]),
            width=int(row["width"]),
            height=int(row["height"]),
            linked=bool(row["linked"]),
            mode=None if row["mode"] is None else _mode(str(row["mode"])),
            interval=None if row["interval_seconds"] is None else int(row["interval_seconds"]),
            paused=None if row["paused"] is None else bool(row["paused"]),
            match=None if row["match_rule"] is None else _match(str(row["match_rule"])),
        )
        for row in connection.execute(
            "SELECT id, x, y, width, height, linked, mode, interval_seconds, paused, match_rule "
            "FROM displays ORDER BY x, y, id"
        )
    )


def _mode(stored: str) -> Mode:
    """A stored **mode**, or the default for a row edited by hand into something else. Static is one: a
    **Display**'s own, never the **Linked settings**'."""
    return Mode(stored) if stored in Mode else Settings.rotation_mode.default


def _match(stored: str) -> Match:
    """A stored **Match**, or the default for a row edited by hand into something else."""
    return Match(stored) if stored in Match else Settings.rotation_match.default


def _in_force(row: DisplayRow, chosen: Settings) -> Match:
    """The **Match** a **Display** goes by: its own once unlinked, else the linked one."""
    return chosen.rotation_match if row.linked or row.match is None else row.match


def _suits(row: DisplayRow, match: Match, width: int, height: int) -> bool:
    """Whether a picture of `width` by `height` suits a remembered **Display** under `match`, by the size
    its row last recorded. The **tick** measures an attached **Display** by its size now, so after a
    resolution change the two disagree until that **tick** records the new size."""
    return suits(match, width=width, height=height, display_width=row.width, display_height=row.height)


def _held(connection: sqlite3.Connection) -> dict[str, _Held]:
    return {
        str(row["id"]): _Held(
            current=None
            if row["current_wallpaper_id"] is None
            else Added(str(row["current_wallpaper_id"]), _moment(row["current_added_at"])),
            next_change_at=None if row["next_change_at"] is None else _moment(row["next_change_at"]),
            stored_next=None if row["next_change_at"] is None else str(row["next_change_at"]),
            own_interval=None if row["linked"] else row["interval_seconds"],
            # Static by its **mode**, as the SQL fragments test it; a static row always names its Favourite.
            static=str(row["static_wallpaper_id"]) if row["mode"] == Mode.STATIC.value else None,
            own_match=None if row["linked"] or row["match_rule"] is None else _match(str(row["match_rule"])),
            own_mode=None if row["linked"] or row["mode"] is None else _mode(str(row["mode"])),
        )
        for row in connection.execute(
            "SELECT id, current_wallpaper_id, current_added_at, next_change_at, linked, interval_seconds, "
            "mode, static_wallpaper_id, match_rule FROM displays"
        )
    }


def _matching(
    favourites: Sequence[FavouriteFile], match: Match, *, width: int, height: int
) -> list[FavouriteFile]:
    """The **Favourites** a **Display** of `width` by `height` walks under `match`, in the order given: the
    one filter step before any **ring** is built. Day and night (wallpapi-9u1) joins here as a second."""
    return [
        each
        for each in favourites
        if suits(match, width=each.width, height=each.height, display_width=width, display_height=height)
    ]


def _next_available(
    mode: Mode, favourites: Sequence[FavouriteFile], was: _Held
) -> tuple[FavouriteFile, Shuffle] | None:
    """The first available **Favourite** of `mode`'s walk from what `was` shows, with where the **Display**
    is in random once it shows it. A file is looked for only as the walk reaches it."""
    by_id = {each.wallpaper_id: each for each in favourites}
    for item, shuffle in _walk(mode, favourites, was):
        candidate = by_id.get(item)
        if candidate is not None and _available(candidate):
            return candidate, shuffle
    return None


def _walk(mode: Mode, favourites: Sequence[FavouriteFile], was: _Held) -> tuple[tuple[str, Shuffle], ...]:
    """Every picture `mode` would show next from what `was` shows, in the order it tries them, each with the
    `Shuffle` the row holds once it shows it: one branch per **mode**, its builder and place rule from
    `taste.ring`. Date added puts a picture that has left the ring back in at its own date added, so the walk
    carries on from where it sat."""
    current = was.current
    members = [Added(each.wallpaper_id, each.added_at) for each in favourites]
    if current is not None and all(each.item != current.item for each in members):
        members.append(current)
    left = _left_random(was)
    return tuple(
        (item, left) for item in onward(date_added(members), None if current is None else current.item)
    )


def _left_random(was: _Held) -> Shuffle:
    """Where a **Display** stands in random once another **mode** changes it: its seed kept and no steps, so
    switched to random it starts a fresh **lap** rather than a stale one from a picture another **mode**
    chose."""
    return Shuffle(was.shuffle.seed, 0)


def _state(
    row: DisplayRow,
    was: _Held,
    favourites: Sequence[FavouriteFile],
    now: dt.datetime,
    attached: frozenset[str] | None,
    chosen: Settings,
) -> DisplayState:
    """One **Display** on the map. A static one has nothing up next once it shows its **Favourite**. A
    rotating one walks what its **Match** allows by its remembered size, as the **tick** does."""
    showing = None if was.current is None else was.current.item
    paused = chosen.rotation_paused if row.linked else bool(row.paused)
    match = _in_force(row, chosen)
    is_attached = _is_attached(row, attached)
    if was.static is None:
        matching = _matching(favourites, match, width=row.width, height=row.height)
        mode = chosen.rotation_mode if row.linked or row.mode is None else row.mode
        step = _next_available(mode, matching, was)
        picked = None if step is None else step[0]
        if not favourites:
            unavailable = Unavailable.NO_FAVOURITES
        elif not matching:
            unavailable = Unavailable.NONE_SUITS
        else:
            unavailable = Unavailable.NOT_IN_LIBRARY
    else:
        favourite = _static_favourite(favourites, was.static)
        picked = favourite if favourite is not None and _available(favourite) else None
        if favourite is None:
            unavailable = Unavailable.STATIC_NOT_A_FAVOURITE
        else:
            unavailable = Unavailable.STATIC_NOT_IN_LIBRARY
        if picked is not None and picked.wallpaper_id == showing:
            return DisplayState(row, is_attached, showing, None, None, None, paused, match)
    if picked is None:
        return DisplayState(row, is_attached, showing, None, None, unavailable, paused, match)
    if not chosen.rotation:
        when = None
    elif was.current is None:
        when = now  # due at every tick, paused or not: `_Held.due`
    else:
        when = None if paused else (was.next_change_at or now)
    return DisplayState(row, is_attached, showing, picked.wallpaper_id, when, None, paused, match)


def _is_attached(row: DisplayRow, attached: frozenset[str] | None) -> bool | None:
    return None if attached is None else row.id in attached


def _static_favourite(favourites: Sequence[FavouriteFile], wallpaper_id: str) -> FavouriteFile | None:
    """A static **Display**'s **Favourite**, if it still is one, its file on the disk or not."""
    return next((each for each in favourites if each.wallpaper_id == wallpaper_id), None)


def _static_available(favourites: Sequence[FavouriteFile], wallpaper_id: str) -> FavouriteFile | None:
    """A static **Display**'s **Favourite**, if it still is one and is available."""
    favourite = _static_favourite(favourites, wallpaper_id)
    return favourite if favourite is not None and _available(favourite) else None


def _available(favourite: FavouriteFile) -> bool:
    """Whether a **Favourite**'s recorded **Library** file is on the disk."""
    return favourite.path is not None and library.on_disk(favourite.path)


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
    *,
    linked_paused: bool,
) -> None:
    """Every attached **Display**'s position, size and last seen, and each changed one's picture and next
    change, in the one write. A paused **Display** gets no next change. A next change that is no longer what
    the **tick** read was moved by a request while it showed (a **Next**, a **Pause**, a Resume), and is kept
    (vjs.19)."""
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
                int(linked_paused),
                None if row.current is None else row.current.item,
                held.get(display_id, _NEW).stored_next,
                None if row.next_change_at is None else iso_utc(row.next_change_at),
                display_id,
            )
            for display_id, row in changed.items()
        ],
    )


_STATIC = f"mode IS '{Mode.STATIC.value}'"
"""A static row: by its **mode**, the one test of static, as `_held` reads it too. `IS`, so a linked row's
NULL **mode** never makes a guard NULL."""


_RECORD_CHANGE = f"""
UPDATE displays SET
    current_wallpaper_id = ?,
    current_added_at = ?,
    next_change_at = CASE
        WHEN paused = 1 OR (linked = 1 AND ?) THEN NULL
        WHEN {_STATIC} AND static_wallpaper_id IS ? THEN NULL
        WHEN next_change_at IS ? THEN ?
        ELSE next_change_at
    END
WHERE id = ?
"""
"""A changed **Display**'s picture, and its next change: none while it is paused, by its own setting or the
linked one, or static on the picture it now shows; else the one the **tick** worked out only if the row
still holds the stored text the **tick** read. Compare-and-set, so a request committed while the **tick**
showed is not overwritten: a Link or a **mode** that ends static then leaves a real next change."""


_SETTLED = f"({_STATIC} AND current_wallpaper_id IS static_wallpaper_id)"
"""A static **Display** showing its **Favourite**: it has no next change, and Next and Resume pass it by.
One not yet showing it is not settled, so Next looks again at once."""

_MOVABLE = f"current_wallpaper_id IS NOT NULL AND NOT {_SETTLED}"
"""A **Display** Next and Resume move: one showing a picture, and not static on it."""


def _linked_own(linked: Settings) -> tuple[str, int, int, str]:
    """`_UNLINK`'s values: the **Linked settings** a row copies when it is unlinked."""
    return (
        linked.rotation_mode.value,
        linked.rotation_interval,
        int(linked.rotation_paused),
        linked.rotation_match.value,
    )


_UNLINK = (
    "UPDATE displays SET linked = 0, mode = ?, interval_seconds = ?, paused = ?, match_rule = ? "
    "WHERE linked = 1"
)
"""A copy of the **Linked settings** into each linked row the caller's condition leaves."""


_LINK = f"""
UPDATE displays SET
    next_change_at = CASE
        WHEN ? THEN NULL
        WHEN (paused = 1 OR {_STATIC}) AND current_wallpaper_id IS NOT NULL THEN ?
        ELSE next_change_at
    END,
    linked = 1, mode = NULL, interval_seconds = NULL, paused = NULL, static_wallpaper_id = NULL,
    match_rule = NULL
WHERE linked = 0
"""
"""Unlinked rows back on the **Linked settings**. One that had no next change of its own, paused or static,
gets the next point on their schedule, unless they are paused."""


_SAVE_DISPLAY = f"""
UPDATE displays SET
    next_change_at = CASE
        WHEN {_STATIC} AND paused IS NOT 1 AND current_wallpaper_id IS NOT NULL THEN ?
        ELSE next_change_at
    END,
    mode = ?, interval_seconds = ?, match_rule = ?, static_wallpaper_id = NULL
WHERE id = ? AND linked = 0
"""
"""An unlinked row's own **mode**, interval and **Match**. A static one leaving static is given the next
point on the shared schedule, which the caller works out on the new interval; any other keeps its next
change."""


_UPSERT_DISPLAY = """
INSERT INTO displays (id, x, y, width, height, last_seen_at) VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT (id) DO UPDATE SET
    x = excluded.x, y = excluded.y, width = excluded.width, height = excluded.height,
    last_seen_at = excluded.last_seen_at
"""
"""A new **Display** comes in linked, by the column's default: it takes the **Linked settings**."""


def _moment(stored: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(stored))


def rotation_loop(
    rotation: Rotation, connect: Callable[[], sqlite3.Connection], stop_event: threading.Event
) -> None:
    """Wait one **tick**, then change whatever is due, until stopped (invariant 12). `connect` gives this
    thread its own connection. Stopping changes nothing: the last wallpapers stay where they are."""
    while not stop_event.wait(TICK_SECONDS):
        rotation.tick(connect())
