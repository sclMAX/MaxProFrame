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
- T4 | S4 | inline, independent verifier (high risk 1) | done (commit with this line)
- T5 | S5 | inline | done: tag v1.23.1 on edae93af, `release` 6203259b, GitHub release; a clean install works in 26.3 and 1.1.4

## Log

- L1 (2027-01-01) Max, on the list of pending points (ValueError, longest_side, Recompute command, End Miter): "los 4 puntos
  y luego release".
- L2 No check of a library (import, folder, editor) refuses an extra value, so S1 happens to a user. The old test asked for
  the error; it is changed.
- L3 T2: the time was in `edge.Vertexes` (9.6 ms of 195 edges, against 0.2 ms of `firstVertex` / `lastVertex`), not in the
  curve. Same length to the last digit in 21 catalog sections, turned in space, plain and mitered; half the time.
- L4 RED on main: `ValueError: Setting Unkown`, and a shared piece recomputed twice. GREEN in 26.3 and 1.1.4.
- L5 T4: re-extruding the end face of a whole square profile, with `OneCut` as in the Notch. 276 cases of 26.3 (23 sections, 4 angles,
  gap, turned, one and two ends) give the same solid and number of faces. 167 -> 65 ms per miter of a 40x3 frame; the planes are
  worked out once, also in the saved ones. Edited projects: the same holes valid, and fewer sketches lose their face.
- L6 T4, independent verification: saved documents of main (26.3 and 1.1.4) open and follow edits the same; lists, PIDs, Folded
  Bar, fingers, copies, undo and reopening are right. It reported holes lost when a tube is turned: with the holes at the same
  points both ways fail in the same 4 of 16 cases, two holes on top of each other, so it is not of the change.
- L7 CI (#344): the slowest 26.3 shard went from 891 to 709 s. Now the slowest is a stable one, 764 s of 840.
- L8 T4, CI of #346 failed in three tests, missed by the modules chosen locally. Two expected an error when the section of a
  mitered side gets wider: now its face is found, the slat touches both sides and the gaps of the pattern are equal. They
  check that, and the error with a miter saved without `OneCut`. The third was a regression in 1.1.4: a post moved and back
  left the sketch of a cutout in `?Face6` with the cutout in `Face6`. `follow_found_face` attaches it again, only when the
  sketch is on the plane of that face.
- L9 T4: FreeCAD 1.1.4 crashed (`OverlayTabWidget::startShow`) in `test_end_miter_folded_bar`, 1 of 10 runs on main and 10 of
  10 with the faster miter. The fault was there before: the End Miter panel recomputed the Folded Bar from `form.destroyed`.
  It now waits until the dialog is deleted. Extend / Cut, Interlock, Folded Bar, Profile Pattern and Drill Hole also may
  recompute there: pending, no crash seen.
- L10 After the release: the other panels of L9 (and Notch, which is made on Extend / Cut) wait too, all with
  `recompute_discarded`. Each has a test that fails on 1.23.1. In 26.3 a panel is made with undo on even when the document has
  it off, so closing Interlock leaves the bar touched, as Cancel does.
