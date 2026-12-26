"""Exact 15-puzzle solver for a timed, many-boards-per-file format.

Approach in one paragraph: A* search whose frontier is bucketed by
f = g + h (deepest g first inside a layer), guided by Manhattan
distance plus the best of four additive pattern-database readings.
Two disjoint 5-5-5 partitions of the fifteen tiles are used -- row
groups (1 2 3 4 8)(5 6 7 9 13)(10 11 12 14 15) and block groups
(1 2 5 6 9)(3 4 7 8 12)(10 11 13 14 15) -- and each partition is
also read on the board reflected across the main diagonal, which is
another legal instance of the same puzzle with the same optimum once
tiles are relabelled to the mirror of their goals.  The maximum of
the four readings (never a sum across partitions, which would count
tiles twice) is admissible, so the first goal node taken from the
lowest f-layer has a proven-minimum slide count.

Tables as deltas.  table.txt holds six tables of 16**5 bytes, zlib
compressed and base64 wrapped so the repo stays plain text.  An entry
is indexed by the cells of its five tiles, four bits each in group
order, and stores the pattern-database distance for that placement,
minimised over all blank positions, minus the group's Manhattan
distance.  Delta storage folds neatly into the running heuristic:
total Manhattan distance, maintained incrementally, plus the largest
delta sum.  Minimising over the blank makes the bound depend only on
tile placement; the cost is a heuristic that is admissible but not
consistent, so the search reopens any state reached with a strictly
smaller g, skips stale stack entries, and drops back to a lower
f-layer whenever an inconsistent child lands below the layer being
drained.

Packed states.  A board is a 64-bit integer, one nibble per cell.
Sliding tile t from cell nb into the blank at b is two XORs.  Nodes
also carry the twelve placement indices (four readings, three groups
each), the four delta sums, the Manhattan total, the blank cell and
the previous blank cell (the immediate reversal is never generated).
A child copies the two small lists and adjusts only the four groups
its tile belongs to; reflected indices move by the transposed cell
difference, because a horizontal slide on the real board is a
vertical slide in the mirror.

I/O.  Boards are whitespace-separated integers, sixteen per board,
read to end of file; answers are minimum slide counts, one per line,
in board order.
"""

import base64
import os
import zlib

GROUPS = (
    (1, 2, 3, 4, 8),
    (5, 6, 7, 9, 13),
    (10, 11, 12, 14, 15),
    (1, 2, 5, 6, 9),
    (3, 4, 7, 8, 12),
    (10, 11, 13, 14, 15),
)

NEIGH = (
    (1, 4),
    (0, 2, 5),
    (1, 3, 6),
    (2, 7),
    (0, 5, 8),
    (1, 4, 6, 9),
    (2, 5, 7, 10),
    (3, 6, 11),
    (4, 9, 12),
    (5, 8, 10, 13),
    (6, 9, 11, 14),
    (7, 10, 15),
    (8, 13),
    (9, 12, 14),
    (10, 13, 15),
    (11, 14),
)

# Cell mirrored across the main diagonal (row and column swap).
TRANSPOSE = tuple((c % 4) * 4 + c // 4 for c in range(16))

# MDT[tile * 16 + cell]: Manhattan distance from cell to tile's goal.
MDT = tuple(
    abs(cell // 4 - (tile - 1) // 4) + abs(cell % 4 - (tile - 1) % 4)
    for tile in range(16)
    for cell in range(16)
)

GOAL = 0
for _cell in range(15):
    GOAL |= (_cell + 1) << (4 * _cell)

TABLES = ()


def _tile_info():
    """For each tile, its slot/table/shift in each of four readings.

    Readings are rows, blocks, reflected rows, reflected blocks.  In
    a reflected reading the subject is the tile whose goal mirrors
    this tile's goal.  Slot layout: reading r owns slots 3r..3r+2.
    """
    group_of = []
    for partition in range(2):
        where = {}
        for gi in range(3):
            for order, tile in enumerate(GROUPS[partition * 3 + gi]):
                where[tile] = (partition * 3 + gi, 4 * order)
        group_of.append(where)
    info = [None] * 16
    for tile in range(1, 16):
        mirror_tile = TRANSPOSE[tile - 1] + 1
        triples = []
        for reading in range(4):
            subject = tile if reading < 2 else mirror_tile
            table, shift = group_of[reading % 2][subject]
            triples.extend((reading * 3 + table % 3, table, shift))
        info[tile] = tuple(triples)
    return tuple(info)


TILE_INFO = _tile_info()


def load_tables():
    """Decode table.txt beside this file into six delta tables."""
    global TABLES
    if TABLES:
        return TABLES
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "table.txt"), "rb") as handle:
        packed = handle.read()
    raw = zlib.decompress(base64.b64decode(packed))
    view = memoryview(raw)
    step = 1 << 20
    TABLES = tuple(view[i * step:(i + 1) * step] for i in range(6))
    return TABLES


def initial_state(cells):
    """Root node parts for a board: board, blank, md, indices, sums."""
    board = 0
    blank = 15
    pos = [0] * 16
    for cell, tile in enumerate(cells):
        board |= tile << (4 * cell)
        pos[tile] = cell
        if tile == 0:
            blank = cell
    md = 0
    for tile in range(1, 16):
        md += MDT[tile * 16 + pos[tile]]
    indices = [0] * 12
    for tile in range(1, 16):
        info = TILE_INFO[tile]
        cell = pos[tile]
        mirrored = TRANSPOSE[cell]
        indices[info[0]] |= cell << info[2]
        indices[info[3]] |= cell << info[5]
        indices[info[6]] |= mirrored << info[8]
        indices[info[9]] |= mirrored << info[11]
    sums = [0, 0, 0, 0]
    for reading in range(4):
        total = 0
        for gi in range(3):
            table = TABLES[(reading % 2) * 3 + gi]
            total += table[indices[reading * 3 + gi]]
        sums[reading] = total
    return board, blank, md, indices, sums


def solve(cells):
    """Minimum number of single-tile slides for one board."""
    board, blank, md, indices, sums = initial_state(cells)
    if board == GOAL:
        return 0
    tables = TABLES
    neigh = NEIGH
    transpose = TRANSPOSE
    tile_info = TILE_INFO
    mdt = MDT
    # Pushing is inlined in the child loop: it runs once per
    # generated node (well over 100k on a hard file), so a helper
    # call there is a measurable slice of the whole budget.
    buckets = [None] * 96
    best = {board: 0}
    h0 = md + max(sums)
    root_layer = [[] for _ in range(65)]
    root_layer[0].append((board, blank, -1, md, indices, sums))
    buckets[h0] = root_layer

    f = h0
    while f < len(buckets):
        layer = buckets[f]
        if layer is None:
            f += 1
            continue
        dropped = -1
        # Deepest g first; a same-layer child has g one above its
        # parent, so the scan pointer steps back up after expanding
        # a node that produced one, instead of stranding it.
        g = 64
        while g >= 0 and dropped < 0:
            stack = layer[g]
            while stack and dropped < 0:
                node = stack.pop()
                board, blank, prev, md, indices, sums = node
                if best.get(board, -1) != g:
                    continue
                if board == GOAL:
                    return g
                g_child = g + 1
                bump = False
                for nb in neigh[blank]:
                    if nb == prev:
                        continue
                    tile = (board >> (4 * nb)) & 15
                    child_board = board ^ (tile << (4 * nb)) \
                        ^ (tile << (4 * blank))
                    known = best.get(child_board)
                    if known is not None and known <= g_child:
                        continue
                    (slot0, tab0, shift0, slot1, tab1, shift1,
                     slot2, tab2, shift2, slot3, tab3, shift3) = \
                        tile_info[tile]
                    d = blank - nb
                    d_t = transpose[blank] - transpose[nb]
                    ni = indices[:]
                    ns = sums[:]
                    old = ni[slot0]
                    new = old + (d << shift0)
                    ni[slot0] = new
                    table = tables[tab0]
                    ns[0] += table[new] - table[old]
                    old = ni[slot1]
                    new = old + (d << shift1)
                    ni[slot1] = new
                    table = tables[tab1]
                    ns[1] += table[new] - table[old]
                    old = ni[slot2]
                    new = old + (d_t << shift2)
                    ni[slot2] = new
                    table = tables[tab2]
                    ns[2] += table[new] - table[old]
                    old = ni[slot3]
                    new = old + (d_t << shift3)
                    ni[slot3] = new
                    table = tables[tab3]
                    ns[3] += table[new] - table[old]
                    base = tile << 4
                    child_md = md + mdt[base + blank] - mdt[base + nb]
                    top = ns[0]
                    if ns[1] > top:
                        top = ns[1]
                    if ns[2] > top:
                        top = ns[2]
                    if ns[3] > top:
                        top = ns[3]
                    child_f = g_child + child_md + top
                    best[child_board] = g_child
                    while child_f >= len(buckets):
                        buckets.extend([None] * 32)
                    child_layer = buckets[child_f]
                    if child_layer is None:
                        child_layer = [[] for _ in range(65)]
                        buckets[child_f] = child_layer
                    child_layer[g_child].append(
                        (child_board, nb, blank, child_md, ni, ns))
                    if child_f < f and (dropped < 0 or child_f < dropped):
                        dropped = child_f
                    elif child_f == f:
                        bump = True
                if bump and dropped < 0:
                    g = g_child
                    break
            else:
                g -= 1
        f = dropped if dropped >= 0 else f + 1
    raise ValueError("unsolvable board")


def solve_text(text):
    numbers = [int(tok) for tok in text.split()]
    return [str(solve(numbers[i:i + 16]))
            for i in range(0, len(numbers) - 15, 16)]


def main():
    os.environ.setdefault("MAKEFUN_INPUT_DIR", "/input")
    os.environ.setdefault("MAKEFUN_OUTPUT_DIR", "/output")
    input_dir = os.environ["MAKEFUN_INPUT_DIR"]
    output_dir = os.environ["MAKEFUN_OUTPUT_DIR"]
    names = []
    if os.path.isdir(input_dir):
        names = sorted(
            name for name in os.listdir(input_dir)
            if os.path.isfile(os.path.join(input_dir, name)))
    inputs = [name for name in names if name.endswith(".in")] or names
    if not inputs:
        return
    load_tables()
    os.makedirs(output_dir, exist_ok=True)
    for name in inputs:
        with open(os.path.join(input_dir, name), "r") as handle:
            answers = solve_text(handle.read())
        stem = os.path.splitext(os.path.basename(name))[0]
        with open(os.path.join(output_dir, stem + ".out"), "w") as handle:
            handle.write("\n".join(answers))
            if answers:
                handle.write("\n")


if __name__ == "__main__":
    main()
