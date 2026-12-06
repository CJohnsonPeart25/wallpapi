"""The **Match**: which **Favourites** suit a **Display**, by their sizes alone.

The rotation filters a **Display**'s **Favourites** through it before building any **ring**, so each
**Display**'s ring holds only what its **Match** allows and rings differ in size. Same ratio is the band the
**Shapes** admit by, `shape.same_ratio`, so a picture admitted for a portrait **Shape** suits a portrait
**Display** (ADR 0037).
"""

from __future__ import annotations

from enum import StrEnum

from wallpapi.taste.shape import same_ratio


class Match(StrEnum):
    """How closely a **Favourite**'s size must suit a **Display**'s. The value is how a setting and a
    `displays` row store it."""

    EXACT = "exact"
    """Exact pixels: the picture's width and height are the **Display**'s, so nothing is scaled."""

    AT_LEAST = "at_least"
    """Same ratio, at least as large: the default. A picture may be shrunk, never blown up."""

    SAME_RATIO = "same_ratio"
    """Same ratio, any size: smaller pictures too, for a **Display** with few **Favourites** of its shape."""

    ANY_SHAPE = "any_shape"
    """Any shape: every **Favourite** suits every **Display**, and the fit mode decides how it is shown."""


def suits(match: Match, *, width: int, height: int, display_width: int, display_height: int) -> bool:
    """Whether a picture of `width` by `height` suits a **Display** of `display_width` by `display_height`
    under `match`. Orientation follows from the ratio. A size with no height has no ratio, so it suits only
    under any shape."""
    if match is Match.ANY_SHAPE:
        return True
    if height <= 0 or display_height <= 0:
        return False
    if match is Match.EXACT:
        return width == display_width and height == display_height
    if not same_ratio(width / height, display_width / display_height):
        return False
    return match is Match.SAME_RATIO or (width >= display_width and height >= display_height)
