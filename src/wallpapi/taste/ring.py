"""**Rings**: how a **Display** walks its **Favourites**, one builder per **mode**, and the one walk onward
round any of them.

A ring is never stored. The rotation rebuilds it from the **Favourites** each time it changes a **Display**,
so one added or overturned joins or leaves it at once, and walks it with `onward` from the picture the
**Display** shows. A picture that has left the ring is put back in at its own place by the caller before the
walk, so the walk carries on from where it sat. Date added is the first builder; journey and random join it.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum


class Mode(StrEnum):
    """How a **Display**'s **ring** is ordered: one builder each, except static, which shows one chosen
    **Favourite** and has no ring. The value is how a setting and a `displays` row store it."""

    DATE_ADDED = "date_added"
    STATIC = "static"


@dataclass(frozen=True, slots=True)
class Added:
    """One **Favourite** as date added sees it: the **Item**, and when the **Judgement** that made it a
    **Favourite** was recorded."""

    item: str
    added_at: dt.datetime


def date_added(favourites: Iterable[Added]) -> tuple[str, ...]:
    """The date added ring: oldest first. One **Judgement**'s **Favourites** share its time, so a tie in
    time falls to the **Item**, and the same **Favourites** always give the same ring."""
    return tuple(each.item for each in sorted(favourites, key=lambda each: (each.added_at, each.item)))


def onward(ring: Sequence[str], current: str | None) -> tuple[str, ...]:
    """One lap of `ring` one way round, starting with the picture after `current` and ending with `current`;
    from the start when nothing is shown or `current` is not in the ring. The rotation takes the first of
    these it can show."""
    if current is None or current not in ring:
        return tuple(ring)
    after = ring.index(current) + 1
    return (*ring[after:], *ring[:after])
