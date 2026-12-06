"""**Shapes**: the one rule for which **Shapes** a width and a height satisfy.

Admitting to the **Pool**, pruning it, the **Refill**'s count per **Shape** and every later reader (a
**Shape**'s stock, the **Library**'s **Shape** column) go through `satisfies` and `shape_of`, and the
**Match** through `same_ratio`, so the band is written once (ADR 0032, ADR 0037).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

RATIO_TOLERANCE = 0.08
"""How far a **Wallpaper**'s own width/height may sit from a named ratio and still count as it.

Wallhaven buckets: a 3440x1440 is 2.39 and served under `21x9`, which is 2.33. Generous on purpose, and still
under half the gap between `16x9` (1.78) and `16x10` (1.60).
"""


@dataclass(frozen=True, slots=True)
class Shape:
    """One **Shape**: the ratios it allows, by Wallhaven's names (`"16x9"`), and its minimum resolution, each
    axis on its own. A value, so an edited **Shape** is a different one."""

    ratios: tuple[str, ...]
    min_width: int
    min_height: int


def satisfies(width: int, height: int, shape: Shape) -> bool:
    """Whether a width and a height meet the **Shape**'s minimum on each axis and sit within
    `RATIO_TOLERANCE` of one of its ratios.

    Computed from the size itself, not Wallhaven's `ratio`, which is rounded; a band because Wallhaven's
    `ratios=` buckets: a 3440x1440 is 2.39 and served under `21x9`.
    """
    if height <= 0 or width < shape.min_width or height < shape.min_height:
        return False
    own = width / height
    return any(
        same_ratio(own, named)
        for named in (ratio_value(ratio) for ratio in shape.ratios)
        if named is not None
    )


def same_ratio(own: float, other: float) -> bool:
    """Whether two width/height ratios count as one: within `RATIO_TOLERANCE`, compared raw, so the band is
    wider in proportion for a portrait ratio than a landscape one (ADR 0037)."""
    return abs(own - other) <= RATIO_TOLERANCE


def shape_of(width: int, height: int, shapes: Sequence[Shape]) -> int | None:
    """The index of the first **Shape** in list order that the size satisfies, or `None`.

    A size satisfying two **Shapes** belongs to the first, so a count by `shape_of` partitions what it
    counts: the counts sum to the whole.
    """
    return next((i for i, shape in enumerate(shapes) if satisfies(width, height, shape)), None)


def ratio_value(named: str) -> float | None:
    """`"16x9"` as 1.777…, or `None`; it is also reached with whatever a hand-edited row holds."""
    width, _, height = named.partition("x")
    try:
        return int(width) / int(height)
    except ValueError, ZeroDivisionError:
        return None
