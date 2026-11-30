"""The one rule for which **Shapes** a width and a height satisfy, tested with plain data.

Admission, the **Refill**'s count per **Shape** and every later reader go through `satisfies` and
`shape_of`, so the band and the per-axis minimum are pinned here once.
"""

from __future__ import annotations

import pytest

from wallpapi.taste.shape import RATIO_TOLERANCE, Shape, ratio_value, satisfies, shape_of

LANDSCAPE = Shape(ratios=("16x9", "16x10", "21x9"), min_width=2560, min_height=1440)
PORTRAIT = Shape(ratios=("9x16",), min_width=1080, min_height=1920)


def test_a_portrait_size_satisfies_a_portrait_shape_and_not_a_landscape_one() -> None:
    assert satisfies(1440, 2560, PORTRAIT)
    assert not satisfies(1440, 2560, LANDSCAPE)


@pytest.mark.parametrize(
    ("width", "height"),
    [(3440, 1440), (3840, 2160), (2560, 1600)],
    ids=["21x9 bucketed at 2.39", "16x9 exactly", "16x10 exactly"],
)
def test_a_size_within_the_band_of_a_named_ratio_satisfies_it(width: int, height: int) -> None:
    assert satisfies(width, height, LANDSCAPE)


@pytest.mark.parametrize(
    ("width", "height"),
    [(2800, 2100), (5120, 1440)],
    ids=["4x3 is no listed ratio", "32x9 is no listed ratio"],
)
def test_a_size_outside_every_band_does_not_satisfy_the_shape(width: int, height: int) -> None:
    assert not satisfies(width, height, LANDSCAPE)


def test_the_band_is_under_half_the_gap_between_16x9_and_16x10() -> None:
    wide, wider = ratio_value("16x10"), ratio_value("16x9")

    assert wide is not None and wider is not None
    assert (wider - wide) / 2 > RATIO_TOLERANCE


@pytest.mark.parametrize(
    ("width", "height"),
    [(2559, 1440), (2560, 1439)],
    ids=["one short of the minimum width", "one short of the minimum height"],
)
def test_the_minimum_is_checked_on_each_axis(width: int, height: int) -> None:
    exact = Shape(ratios=("16x9",), min_width=2560, min_height=1440)

    assert satisfies(2560, 1440, exact)
    assert not satisfies(width, height, exact)


def test_no_height_satisfies_nothing() -> None:
    assert not satisfies(3840, 0, Shape(ratios=("16x9",), min_width=0, min_height=0))


@pytest.mark.parametrize("named", ["16:9", "widescreen", "16x0", ""])
def test_a_ratio_that_is_not_width_x_height_has_no_value_and_matches_nothing(named: str) -> None:
    assert ratio_value(named) is None
    assert not satisfies(3840, 2160, Shape(ratios=(named,), min_width=0, min_height=0))


def test_a_size_takes_the_first_shape_it_satisfies_in_list_order() -> None:
    wide = Shape(ratios=("16x9",), min_width=1920, min_height=1080)
    big = Shape(ratios=("16x9",), min_width=3840, min_height=2160)

    assert shape_of(3840, 2160, [wide, big]) == 0
    assert shape_of(3840, 2160, [big, wide]) == 0
    assert shape_of(1920, 1080, [big, wide]) == 1


def test_a_size_no_shape_admits_has_none() -> None:
    assert shape_of(1280, 720, [LANDSCAPE, PORTRAIT]) is None
    assert shape_of(3840, 2160, []) is None
