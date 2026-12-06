"""The **Match**: which **Favourites** suit a **Display**, by size alone, tested with plain numbers.

Same ratio is the band `RATIO_TOLERANCE` sets, the one the **Shapes** admit by, compared on raw width over
height (ADR 0037).
"""

from __future__ import annotations

import pytest

from wallpapi.taste.match import Match, fits
from wallpapi.taste.shape import RATIO_TOLERANCE

UHD = (3840, 2160)
"""A 16:9 **Display**, 1.777…"""


def _fits(match: Match, image: tuple[int, int], display: tuple[int, int] = UHD) -> bool:
    return fits(match, width=image[0], height=image[1], display_width=display[0], display_height=display[1])


def test_exact_pixels_fits_only_the_display_s_own_size() -> None:
    assert _fits(Match.EXACT, (3840, 2160))
    assert not _fits(Match.EXACT, (3841, 2160))
    assert not _fits(Match.EXACT, (3840, 2159))
    assert not _fits(Match.EXACT, (7680, 4320))


def test_same_ratio_at_least_as_large_fits_a_same_ratio_picture_no_smaller_on_either_axis() -> None:
    assert _fits(Match.AT_LEAST, (3840, 2160))
    assert _fits(Match.AT_LEAST, (5120, 2880))
    assert not _fits(Match.AT_LEAST, (3839, 2160))
    assert not _fits(Match.AT_LEAST, (3840, 2159))
    assert not _fits(Match.AT_LEAST, (2560, 1440))
    assert not _fits(Match.AT_LEAST, (4800, 3600))


def test_same_ratio_any_size_fits_a_smaller_picture_of_the_ratio_but_no_other_ratio() -> None:
    assert _fits(Match.SAME_RATIO, (1920, 1080))
    assert _fits(Match.SAME_RATIO, (7680, 4320))
    assert not _fits(Match.SAME_RATIO, (2160, 3840))
    assert not _fits(Match.SAME_RATIO, (3200, 2400))


def test_any_shape_fits_every_picture() -> None:
    assert _fits(Match.ANY_SHAPE, (2160, 3840))
    assert _fits(Match.ANY_SHAPE, (640, 480))
    assert _fits(Match.ANY_SHAPE, (2160, 3840), display=(1080, 1920))


def test_a_portrait_display_fits_portrait_pictures_and_a_landscape_one_landscape() -> None:
    portrait, landscape = (1080, 1920), (1920, 1080)

    assert _fits(Match.AT_LEAST, (2160, 3840), display=portrait)
    assert not _fits(Match.AT_LEAST, (3840, 2160), display=portrait)
    assert _fits(Match.AT_LEAST, (3840, 2160), display=landscape)
    assert not _fits(Match.AT_LEAST, (2160, 3840), display=landscape)


@pytest.mark.parametrize("match", [Match.AT_LEAST, Match.SAME_RATIO])
def test_same_ratio_is_the_band_either_side_of_the_display_s_ratio(match: Match) -> None:
    """Pictures a few hundredths either side of the band's edge, on a 16:9 **Display** and 8000 pixels high,
    so either axis is larger than the **Display**'s."""
    ratio = 3840 / 2160
    height = 8000
    just_inside = (int((ratio + RATIO_TOLERANCE - 0.005) * height), height)
    just_outside = (int((ratio + RATIO_TOLERANCE + 0.005) * height), height)
    narrow_inside = (int((ratio - RATIO_TOLERANCE + 0.005) * height), height)
    narrow_outside = (int((ratio - RATIO_TOLERANCE - 0.005) * height), height)

    assert _fits(match, just_inside)
    assert _fits(match, narrow_inside)
    assert not _fits(match, just_outside)
    assert not _fits(match, narrow_outside)


def test_a_bucketed_21x9_picture_fits_a_21x9_display_as_the_shapes_admit_it() -> None:
    """3440x1440 is 2.39 and 2560x1080 is 2.37; Wallhaven serves both under `21x9`."""
    assert _fits(Match.AT_LEAST, (3440, 1440), display=(2560, 1080))


def test_the_band_is_raw_width_over_height_so_it_is_wider_for_a_portrait_display() -> None:
    """0.08 either side of 0.5625 lets a 10:16 picture through; 0.08 either side of 1.78 keeps 16:10 out.
    One band for the **Shapes** and the **Match** (ADR 0037)."""
    assert _fits(Match.SAME_RATIO, (1200, 1920), display=(1080, 1920))
    assert not _fits(Match.SAME_RATIO, (1920, 1200), display=(1920, 1080))


def test_a_display_with_no_height_fits_only_any_shape() -> None:
    assert not _fits(Match.SAME_RATIO, (1920, 1080), display=(1920, 0))
    assert not _fits(Match.AT_LEAST, (1920, 1080), display=(1920, 0))
    assert _fits(Match.ANY_SHAPE, (1920, 1080), display=(1920, 0))


def test_a_picture_with_no_height_fits_only_any_shape() -> None:
    assert not _fits(Match.SAME_RATIO, (1920, 0))
    assert _fits(Match.ANY_SHAPE, (1920, 0))
