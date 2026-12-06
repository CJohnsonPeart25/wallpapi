"""The **ring** builders and the one walk onward round a ring, tested with plain data.

The rotation rebuilds a **Display**'s ring from its **Favourites** whenever it changes the **Display**, and
walks it with `onward`; date added is the first builder. Random's ring is a stable shuffle from a seed, walked
one **lap** at a time by `random_onward`.
"""

from __future__ import annotations

import datetime as dt

from wallpapi.taste.ring import Added, Shuffle, date_added, onward, random_onward, reshuffle, shuffled


def _at(second: int) -> dt.datetime:
    return dt.datetime(2026, 11, 29, 9, 0, second, tzinfo=dt.UTC)


def test_date_added_puts_the_oldest_favourite_first() -> None:
    favourites = [Added("c", _at(3)), Added("a", _at(1)), Added("b", _at(2))]

    assert date_added(favourites) == ("a", "b", "c")


def test_favourites_added_at_one_moment_come_in_item_order() -> None:
    # One **Judgement**'s **Favourites** share its recorded time.
    favourites = [Added("z", _at(1)), Added("m", _at(1)), Added("a", _at(2))]

    assert date_added(favourites) == ("m", "z", "a")


def test_date_added_of_no_favourites_is_an_empty_ring() -> None:
    assert date_added([]) == ()


def test_onward_starts_after_the_current_picture_and_ends_with_it() -> None:
    assert onward(("a", "b", "c", "d"), "b") == ("c", "d", "a", "b")


def test_onward_from_the_last_picture_wraps_to_the_oldest() -> None:
    assert onward(("a", "b", "c"), "c") == ("a", "b", "c")


def test_onward_with_nothing_shown_starts_from_the_oldest() -> None:
    assert onward(("a", "b", "c"), None) == ("a", "b", "c")


def test_onward_from_a_picture_not_in_the_ring_starts_from_the_oldest() -> None:
    assert onward(("a", "b"), "gone") == ("a", "b")


def test_onward_round_a_ring_of_one_comes_back_to_it() -> None:
    assert onward(("a",), "a") == ("a",)


IDS = tuple(f"wp{n:04d}" for n in range(20))


def test_a_shuffle_holds_every_favourite_once_and_one_seed_gives_one_ring_whatever_the_order() -> None:
    ring = shuffled(IDS, seed=7)

    assert sorted(ring) == list(IDS)
    assert shuffled(reversed(IDS), seed=7) == ring
    assert ring != IDS


def test_different_seeds_give_different_rings() -> None:
    assert len({shuffled(IDS, seed) for seed in range(5)}) == 5


def test_a_favourite_added_or_removed_leaves_every_other_in_its_order() -> None:
    ring = shuffled(IDS, seed=7)
    added = shuffled((*IDS, "new"), seed=7)
    removed = shuffled(IDS[1:], seed=7)

    assert tuple(each for each in added if each != "new") == ring
    assert removed == tuple(each for each in ring if each != IDS[0])


def _seed_starting_with(item: str, *, items: tuple[str, ...] = IDS) -> int:
    """A seed whose ring starts with `item`, found by search."""
    return next(seed for seed in range(10_000) if shuffled(items, seed)[0] == item)


def test_a_fresh_seed_walks_its_whole_ring_from_the_start() -> None:
    ring = shuffled(IDS, seed=7)

    walk = random_onward(IDS, Shuffle(seed=7, steps=0), current="elsewhere", next_seed=99)

    assert walk == tuple((each, Shuffle(seed=7, steps=1)) for each in ring)


def test_a_lap_under_way_walks_the_rest_of_its_ring_and_then_the_next_lap() -> None:
    ring = shuffled(IDS, seed=7)
    next_lap = shuffled(IDS, seed=99)
    assert next_lap[0] != ring[5]

    walk = random_onward(IDS, Shuffle(seed=7, steps=6), current=ring[5], next_seed=99)

    assert walk == (
        *((each, Shuffle(seed=7, steps=7)) for each in ring[6:]),
        *((each, Shuffle(seed=99, steps=1)) for each in next_lap),
    )


def test_a_picture_that_has_left_the_ring_keeps_its_place_and_the_lap_carries_on_after_it() -> None:
    ring = shuffled(IDS, seed=7)
    left = tuple(each for each in IDS if each != ring[5])

    walk = random_onward(left, Shuffle(seed=7, steps=6), current=ring[5], next_seed=99)

    assert tuple(each for each, shuffle in walk if shuffle.seed == 7) == ring[6:]


def test_the_last_picture_of_a_lap_goes_straight_to_the_next() -> None:
    ring = shuffled(IDS, seed=7)

    walk = random_onward(IDS, Shuffle(seed=7, steps=20), current=ring[-1], next_seed=99)

    assert walk == tuple((each, Shuffle(seed=99, steps=1)) for each in shuffled(IDS, seed=99))


def test_a_lap_never_starts_with_the_picture_shown() -> None:
    current = shuffled(IDS, seed=7)[-1]
    starts_with_it = _seed_starting_with(current)

    walk = random_onward(IDS, Shuffle(seed=7, steps=20), current=current, next_seed=starts_with_it)
    fresh = random_onward(IDS, Shuffle(seed=starts_with_it, steps=0), current=current, next_seed=99)

    for lap in (walk, fresh):
        assert lap[0][0] != current
        assert sorted(each for each, _ in lap) == list(IDS)
        assert len({shuffle for _, shuffle in lap}) == 1
        assert lap[0][1].seed != starts_with_it


def test_a_ring_of_one_comes_round_to_the_same_picture() -> None:
    walk = random_onward(("a",), Shuffle(seed=7, steps=1), current="a", next_seed=99)

    assert walk == (("a", Shuffle(seed=99, steps=1)),)


def test_no_favourites_give_an_empty_walk() -> None:
    assert random_onward((), Shuffle(seed=7, steps=3), current="gone", next_seed=99) == ()


def test_reshuffle_gives_one_new_seed_for_each_seed() -> None:
    assert reshuffle(7) == reshuffle(7)
    assert len({reshuffle(seed) for seed in range(100)} - set(range(100))) == 100
    assert all(0 <= reshuffle(seed) < 2**63 for seed in range(100))
