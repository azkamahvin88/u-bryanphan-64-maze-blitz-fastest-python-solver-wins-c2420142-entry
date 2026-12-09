"""64-Maze Blitz: fastest exact shortest-path solver for a batch of grid mazes.

Reads T mazes (R C, then R rows of '.', '#', 'S', 'E') and writes one line
per maze: the fewest 4-directional steps from S to E, or -1 if unreachable.

How it is fast
---------------
* Whole-grid bit-parallel BFS: the open cells of a maze live in one Python
  int (one bit per cell, rows separated by two zero padding bits so a shift
  can never wrap from one row into the next). One BFS layer is four shifts,
  three ORs and two ANDs on that int -- about a dozen big-int ops no matter
  how wide the frontier is -- instead of touching every cell.
* No-wall fast path: a maze without a single '#' is answered by the
  Manhattan distance, with no mask built at all.
* Corridor fallback: a bit-parallel layer costs the same whether the
  frontier holds one cell or ten thousand, so on long narrow mazes (snakes,
  perfect mazes) it loses to a plain level-by-level cell BFS. Every 128
  layers the solver checks how many cells the last window visited; if the
  frontier averaged under 6 cells a layer over TWO such windows in a row
  it restarts that maze with the cell BFS, which costs ~0.5 us per cell
  instead of ~3 us per layer. A single slow window is not enough evidence
  -- a maze can squeeze through a narrow gap and then open up, where the
  bit BFS is far faster -- so the check needs sustained slow growth.

Layout of the bit grid
----------------------
Rows are joined into one '0'/'1' string, rows separated by '00', and read
as a binary int. Bit (r, c) is L - 1 - r * (C + 2) - c, so moving right is
a shift right by 1, left a shift left by 1, down a shift right by C + 2
and up a shift left by C + 2; the padding bits (and the int's ends) stop
every move at the grid's edges.

Grading runs main.py once per test: it reads the batch from /input/<id>.in
and writes the answers to /output/<id>.out. When there is no /input file
(local sample check) it reads stdin and writes stdout instead.
"""

import os
import sys

# '#' -> '0', 'S'/'E'/'.' -> '1' (open cells, as bits of the mask)
_TAB = bytes.maketrans(b"#SE.", b"0111")
# '#' -> 0, 'S'/'E'/'.' -> 1 (open cells, as bytes of the cell grid)
_TAB2 = bytes.maketrans(b"#SE.", b"\x00\x01\x01\x01")


def _solve_cell(rows, R, C, sr, sc, er, ec):
    """Level-by-level BFS on a flat padded bytearray grid.

    Used when the bit-parallel BFS is the wrong tool: long corridors where
    the frontier stays tiny for thousands of layers.
    """
    W = C + 2
    g = bytearray(b"\x00" * W)
    for row in rows:
        g += b"\x00" + row.translate(_TAB2) + b"\x00"
    g += b"\x00" * W
    s = (sr + 1) * W + (sc + 1)
    e = (er + 1) * W + (ec + 1)
    g[s] = 0
    frontier = [s]
    level = 0
    while frontier:
        level += 1
        nxt = []
        ap = nxt.append
        for i in frontier:
            j = i - 1
            if g[j] == 1:
                if j == e:
                    return level
                g[j] = 0
                ap(j)
            j = i + 1
            if g[j] == 1:
                if j == e:
                    return level
                g[j] = 0
                ap(j)
            j = i - W
            if g[j] == 1:
                if j == e:
                    return level
                g[j] = 0
                ap(j)
            j = i + W
            if g[j] == 1:
                if j == e:
                    return level
                g[j] = 0
                ap(j)
        frontier = nxt
    return -1


def _solve_one(rows, R, C):
    """Shortest S->E distance for one maze, or -1 when unreachable."""
    sr = sc = er = ec = -1
    has_wall = False
    for r, row in enumerate(rows):
        if not has_wall and b"#" in row:
            has_wall = True
        j = row.find(b"S")
        if j >= 0:
            sr, sc = r, j
        j = row.find(b"E")
        if j >= 0:
            er, ec = r, j
    if not has_wall:
        # Nothing blocks a straight walk: Manhattan distance is exact.
        return abs(sr - er) + abs(sc - ec)

    W = C + 2
    # One binary int for the whole grid; '00' between rows is the padding.
    s = b"00".join(row.translate(_TAB) for row in rows)
    L = R * C + 2 * (R - 1)
    mask = int(s, 2)
    total_open = mask.bit_count()
    ebit = 1 << (L - 1 - er * W - ec)
    f = 1 << (L - 1 - sr * W - sc)
    avail = mask & ~f
    dist = 0
    prev_vis = 0
    slow_windows = 0
    while f:
        dist += 1
        t = (f << 1) | (f >> 1) | (f << W) | (f >> W)
        f = t & avail
        if f & ebit:
            return dist
        avail ^= f
        if (dist & 127) == 0:
            # Corridor check: few cells visited per layer over a sustained
            # 128-layer window means the bit-parallel layers are wasted
            # motion; switch to cell BFS. Two slow windows in a row are
            # required: one slow window can just be a narrow gap the maze
            # squeezes through before opening up again, where the bit BFS
            # is far faster, and a maze that finishes soon after one slow
            # window never pays for the restart.
            vis = total_open - avail.bit_count()
            if vis - prev_vis < 768:
                slow_windows += 1
                if slow_windows >= 2:
                    return _solve_cell(rows, R, C, sr, sc, er, ec)
            else:
                slow_windows = 0
            prev_vis = vis
    return -1


def main():
    data = None
    out_path = None
    try:
        names = os.listdir("/input")
    except OSError:
        names = []
    in_files = sorted(n for n in names if n.endswith(".in"))
    if in_files:
        with open("/input/" + in_files[0], "rb") as fh:
            data = fh.read()
        out_path = "/output/" + in_files[0][:-3] + ".out"
    else:
        data = sys.stdin.buffer.read()

    toks = data.split()
    t = int(toks[0])
    idx = 1
    out = []
    ap = out.append
    for _ in range(t):
        R = int(toks[idx])
        C = int(toks[idx + 1])
        idx += 2
        rows = toks[idx:idx + R]
        idx += R
        ap(str(_solve_one(rows, R, C)))

    text = "\n".join(out) + "\n"
    if out_path is not None:
        os.makedirs("/output", exist_ok=True)
        with open(out_path, "w") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
