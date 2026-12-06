"""**Rings**: how a **Display** walks its **Favourites**, one builder per **mode**, and the one walk onward
round any of them.

A ring is never stored. The rotation rebuilds it from the **Favourites** each time it changes a **Display**,
so one added or overturned joins or leaves it at once, and walks it with `onward` from the picture the
**Display** shows. A picture that has left the ring is put back in at its own place by the caller before the
walk, so the walk carries on from where it sat. Date added is the first builder; journey joins it.

Random walks a ring shuffled from a seed one **lap** at a time, every picture once before the next lap's
shuffle, and places a **Display** by its `Shuffle`: the picture after the one it shows in the seed's order,
which holds while the **Favourites** change, since the shuffle is stable. A picture that left keeps its place
by its key, with nothing put back.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum


class Mode(StrEnum):
    """How a **Display**'s **ring** is ordered: one builder each, except static, which shows one chosen
    **Favourite** and has no ring. The value is how a setting and a `displays` row store it."""

    RANDOM = "random"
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


def shuffled(items: Iterable[str], seed: int) -> tuple[str, ...]:
    """The random ring: `items` in an order drawn from `seed`, each placed by a key hashed from the seed and
    its own id. The same seed always gives the same ring, whatever order `items` come in, and the ring is
    stable: an id added takes its own place, and one removed leaves every other where it was, so a lap
    walked while the **Favourites** change shows none twice. A tie in key falls to the id."""
    return tuple(sorted(set(items), key=lambda item: (_key(seed, item), item)))


def _key(seed: int, item: str) -> bytes:
    """Where `item` falls in the random ring of `seed`: `blake2b`, so the same in every process and every
    Python, as the built-in `hash` of a string is not."""
    return hashlib.blake2b(f"{seed}\0{item}".encode(), digest_size=8).digest()


def reshuffle(seed: int) -> int:
    """A seed drawn from `seed` alone, in `[0, 2**63)`, so SQLite's signed integer holds it: how a lap that
    would start with the picture shown passes to another ring."""
    digest = hashlib.blake2b(seed.to_bytes(16, "big", signed=True), digest_size=8).digest()
    return int.from_bytes(digest) >> 1


@dataclass(frozen=True, slots=True)
class Shuffle:
    """Where a **Display** is in random: the seed of the **lap** it walks, and how many pictures it has shown
    under that seed. Steps 0 is a fresh seed, whose lap starts from its ring's start."""

    seed: int
    steps: int


def random_onward(
    items: Iterable[str], shuffle: Shuffle, current: str | None, next_seed: int
) -> tuple[tuple[str, Shuffle], ...]:
    """Random's walk from `current`, each picture with the `Shuffle` the **Display** holds once it shows it;
    the rotation shows the first it can.

    Under a fresh seed, the seed's whole ring. Otherwise the rest of the **lap**, the pictures keyed after
    `current` (which keeps its place by its key when it has left the ring, so the walk carries on from where
    it sat), then the whole next lap under `next_seed`. So a lap ends when nothing it can show is left after
    the picture shown, which while the ring is unchanged is when the steps reach its size. A lap never starts
    with the picture shown, unless the ring holds only that one."""
    members = frozenset(items)
    if shuffle.steps == 0 or current is None:
        return _lap(members, shuffle.seed, current)
    rest = tuple(
        (item, Shuffle(shuffle.seed, shuffle.steps + 1))
        for item in shuffled(members, shuffle.seed)
        if (_key(shuffle.seed, item), item) > (_key(shuffle.seed, current), current)
    )
    return (*rest, *_lap(members, next_seed, current))


def _lap(members: frozenset[str], seed: int, current: str | None) -> tuple[tuple[str, Shuffle], ...]:
    """A whole lap from its start, under `seed`, or under the first seed `reshuffle` draws from it whose ring
    does not start with `current`."""
    ring = shuffled(members, seed)
    while len(ring) > 1 and ring[0] == current:
        seed = reshuffle(seed)
        ring = shuffled(members, seed)
    return tuple((item, Shuffle(seed, 1)) for item in ring)


def onward(ring: Sequence[str], current: str | None) -> tuple[str, ...]:
    """One lap of `ring` one way round, starting with the picture after `current` and ending with `current`;
    from the start when nothing is shown or `current` is not in the ring. The rotation takes the first of
    these it can show."""
    if current is None or current not in ring:
        return tuple(ring)
    after = ring.index(current) + 1
    return (*ring[after:], *ring[:after])
