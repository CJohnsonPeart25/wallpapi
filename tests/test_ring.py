"""The **ring** builders and the one walk onward round a ring, tested with plain data.

The rotation rebuilds a **Display**'s ring from its **Favourites** whenever it changes the **Display**, and
walks it with `onward`; date added is the first builder.
"""

from __future__ import annotations

import datetime as dt

from wallpapi.taste.ring import Added, date_added, onward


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
