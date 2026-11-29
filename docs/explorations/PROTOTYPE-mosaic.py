"""PROTOTYPE, throwaway: the Mosaic layout as Python, a port of the prototype's seeds and score
(wallpapi-vjs.10).

Data in, data out. A tile is (id, width, height). The room is width x height in any unit, the gap in the
same unit; positions come back as fractions of the arrangement's height H, so CSS can scale them.

Run: `uv run python docs/explorations/PROTOTYPE-mosaic.py docs/explorations/PROTOTYPE-mosaic-cases.json`,
which prints its score beside the browser prototype's for the same 15 Batches.
"""

import json
import math
import sys
from dataclasses import dataclass, field


@dataclass
class Node:
    """A tile (`tile` set) or two nodes side by side or stacked. width = a * height + b * gap."""

    tile: tuple[str, int, int] | None = None
    side: bool = False
    kids: list[Node] = field(default_factory=list["Node"])
    a: float = 0.0
    b: float = 0.0


def ratio(tile: tuple[str, int, int]) -> float:
    return tile[1] / tile[2]


def annotate(node: Node) -> None:
    if node.tile is not None:
        node.a, node.b = ratio(node.tile), 0.0
        return
    one, two = node.kids
    annotate(one)
    annotate(two)
    if node.side:
        node.a, node.b = one.a + two.a, one.b + two.b + 1
    else:
        node.a = 1 / (1 / one.a + 1 / two.a)
        node.b = node.a * (one.b / one.a + two.b / two.a - 1)


def chain(nodes: list[Node], side: bool) -> Node:
    tree = nodes[0]
    for node in nodes[1:]:
        tree = Node(side=side, kids=[tree, node])
    return tree


def cells(tiles: list[tuple[str, int, int]]) -> list[Node]:
    """Portraits paired side by side, landscapes paired stacked; an odd portrait alone, an odd landscape
    joining the last landscape pair as a stack of three."""
    out: list[tuple[bool, list[tuple[str, int, int]]]] = []
    used: set[int] = set()
    for i, tile in enumerate(tiles):
        if i in used:
            continue
        used.add(i)
        landscape = ratio(tile) >= 1
        partner = next(
            (k for k in range(i + 1, len(tiles)) if k not in used and (ratio(tiles[k]) >= 1) == landscape),
            None,
        )
        if partner is None:
            stacks = [members for side, members in out if not side and len(members) > 1]
            if landscape and stacks:
                stacks[-1].append(tile)
            else:
                out.append((not landscape, [tile]))
            continue
        used.add(partner)
        out.append((not landscape, [tile, tiles[partner]]))
    return [chain([Node(tile=t) for t in members], side) for side, members in out]


def rows_tree(row_cells: list[Node], rows: int) -> Node:
    for cell in row_cells:
        annotate(cell)
    total = sum(cell.a for cell in row_cells)
    groups: list[list[Node]] = [[]]
    width = 0.0
    for cell in row_cells:
        if width >= total / rows * len(groups) and len(groups) < rows:
            groups.append([])
        groups[-1].append(cell)
        width += cell.a
    return chain([chain(group, True) for group in groups if group], False)


def halved(tiles: list[tuple[str, int, int]], target: float) -> Node:
    if len(tiles) == 1:
        return Node(tile=tiles[0])
    n, k = len(tiles), len(tiles) // 2
    side = target >= 1
    t1, t2 = (target * k / n, target * (n - k) / n) if side else (target * n / k, target * n / (n - k))
    return Node(side=side, kids=[halved(tiles[:k], t1), halved(tiles[k:], t2)])


def areas(node: Node, height: float, gap: float, out: list[float]) -> None:
    if node.tile is not None:
        out.append(node.a * height * height)
        return
    if node.side:
        for kid in node.kids:
            areas(kid, height, gap, out)
        return
    width = node.a * height + node.b * gap
    for kid in node.kids:
        areas(kid, (width - kid.b * gap) / kid.a, gap, out)


def score(tree: Node, room_w: float, room_h: float, gap: float) -> float:
    """Picture area over room area, times exp(-2 x the spread of log picture areas)."""
    annotate(tree)
    height = min(room_h, (room_w - tree.b * gap) / tree.a)
    found: list[float] = []
    areas(tree, height, gap, found)
    if min(found) <= 0:
        return 0.0
    logs = [math.log(x) for x in found]
    mean = sum(logs) / len(logs)
    spread = math.sqrt(sum((x - mean) ** 2 for x in logs) / len(logs))
    return sum(found) / (room_w * room_h) * math.exp(-2 * spread)


def spread_order(tiles: list[tuple[str, int, int]]) -> list[tuple[str, int, int]]:
    land = [t for t in tiles if ratio(t) >= 1]
    port = [t for t in tiles if ratio(t) < 1]
    out: list[tuple[str, int, int]] = []
    i = j = 0
    while i < len(land) or j < len(port):
        if j < len(port) and (i >= len(land) or j / len(port) <= i / len(land)):
            out.append(port[j])
            j += 1
        else:
            out.append(land[i])
            i += 1
    return out


def mosaic(tiles: list[tuple[str, int, int]], room_w: float, room_h: float, gap: float) -> tuple[Node, float]:
    """The best of the seeds: Pairs' cells in every row count, and three top-down halvings."""
    port = [t for t in tiles if ratio(t) < 1]
    land = [t for t in tiles if ratio(t) >= 1]
    seeds = [halved(order, room_w / room_h) for order in (tiles, port + land, spread_order(tiles))]
    pairs = cells(tiles)
    seeds += [rows_tree(cells(tiles), rows) for rows in range(1, len(pairs) + 1)]
    return max(((tree, score(tree, room_w, room_h, gap)) for tree in seeds), key=lambda pair: pair[1])


def place(
    node: Node,
    x: tuple[float, float],
    y: tuple[float, float],
    h: tuple[float, float],
    out: list[tuple[str, tuple[float, float], tuple[float, float], tuple[float, float]]],
) -> None:
    """Every position as (k, c) meaning k * H + c * gap: what CSS gets as calc()."""

    def width(n: Node, hh: tuple[float, float]) -> tuple[float, float]:
        return (hh[0] * n.a, hh[1] * n.a + n.b)

    if node.tile is not None:
        out.append((node.tile[0], x, y, width(node, h)))
        return
    one, two = node.kids
    if node.side:
        place(one, x, y, h, out)
        w1 = width(one, h)
        place(two, (x[0] + w1[0], x[1] + w1[1] + 1), y, h, out)
        return
    w = width(node, h)
    h1 = ((w[0]) / one.a, (w[1] - one.b) / one.a)
    h2 = ((w[0]) / two.a, (w[1] - two.b) / two.a)
    place(one, x, y, h1, out)
    place(two, x, (y[0] + h1[0], y[1] + h1[1] + 1), h2, out)


if __name__ == "__main__":
    import time

    with open(sys.argv[1]) as file:
        cases = json.load(file)
    for case in cases:
        tiles = [tuple(t) for t in case["tiles"]]
        started = time.perf_counter()
        tree, best = mosaic(tiles, 1550, 640, 12)  # type: ignore[arg-type]
        ms = (time.perf_counter() - started) * 1000
        laid: list = []
        place(tree, (0, 0), (0, 0), (1, 0), laid)
        assert sorted(t[0] for t in laid) == sorted(t[0] for t in tiles)
        print(f"p={case['portrait']} n={case['n']:2} python={best:.3f} js={case['score']:.3f} {ms:.1f}ms")
