# Library values, faster recomputes and release 1.23.1

Branches `fix/unknown-size-value` (T1 to T3) and `perf/end-miter` (T4), worktree `.freecad-test/wt-work`, from main
2e716a25. Two pull requests. Tests: `ci/run_tests.py` with the 26.3 and 1.1.4 images.

## Specs

- **S1** `ValueError "Setting Unkown"` of `on_size_changed`: a size of a library with a value the panel does not know, or
  one that is not a number, is chosen as any other. That value is not used and the Report view names it. Before, the panel
  raised with its signals off and stopped answering.
- **S2** `longest_side` takes about 45 % of the recompute of a V-slot: faster, same length.
- **S3** "Recompute MaxProFrame objects" repeats shared pieces (60 recomputes for 24 objects): each object once, after
  those it is made from.
- **S4** End Miter faster when it extends. Trims already saved keep their shape and the names of their faces.
- **S5** Release 1.23.1.

## Tasks

- T1 | S1 | inline | done (commit with this line)
- T2 | S2 | inline | done (commit with this line)
- T3 | S3 | inline | done (commit with this line)
- T4 | S4 | inline, independent verifier (high risk 1) | pending
- T5 | S5 | inline | pending, after T1 to T4 are in main

## Log

- L1 (2027-01-01) Max, on the list of pending points (ValueError, longest_side, Recompute command, End Miter): "los 4 puntos
  y luego release".
- L2 No check of a library (import, folder, editor) refuses an extra value, so S1 happens to a user. The old test asked for
  the error; it is changed.
- L3 T2: the time was in `edge.Vertexes` (9.6 ms of 195 edges, against 0.2 ms of `firstVertex` / `lastVertex`), not in the
  curve. Same length to the last digit in 21 catalog sections, turned in space, plain and mitered; half the time.
- L4 RED on main: `ValueError: Setting Unkown`, and a shared piece recomputed twice. GREEN in 26.3 and 1.1.4.
