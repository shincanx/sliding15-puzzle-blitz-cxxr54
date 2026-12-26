# Sliding 15-Puzzle Blitz solver

[![make.fun bounty](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/shincanx/sliding15-puzzle-blitz-cxxr54/rank.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/shincanx/sliding15-puzzle-blitz-cxxr54/reward.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)

An exact solver for the Sliding 15-Puzzle Blitz bounty on
[make.fun](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012).
For each board in the input file it prints the minimum number of
single-tile slides, one integer per board, in input order.

## Method

A* search with nodes bucketed by `f = g + h` and, inside a layer, by
descending `g`. The heuristic is Manhattan distance plus the largest
of four additive pattern-database delta sums: two disjoint 5-5-5 tile
partitions (row groups and block groups), each also read on the board
reflected across the main diagonal. The six precomputed delta tables
live in `table.txt` (zlib-compressed, base64-wrapped text) and are
loaded once per run. States are packed into a single 64-bit nibble
integer; placement indices and delta sums are updated incrementally
per slide, and states reopen whenever reached with a smaller `g`
because the min-over-blank tables make the heuristic admissible but
not consistent.

## Layout

- `main.py` — the solver (Python 3.13, standard library only)
- `table.txt` — precomputed pattern-database delta tables
- `LICENSE` — MIT

Input is read from `$MAKEFUN_INPUT_DIR` (`/input` by default) and
answers are written to `$MAKEFUN_OUTPUT_DIR` (`/output` by default),
one `.out` file per `.in` file.
