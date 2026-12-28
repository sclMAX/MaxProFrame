# Extend / Cut that leaves a straight profile going through its target

Branch `fix/extend-cut-through-target`, own PR. Started 2026-12-27. Order: Specs, Tasks, Log.

## Specs
- S1 Auto (user): "Que dé error y pida elegir el lado". Only with the side on Auto, a whole target, the piece behind the
  face it ends on and a real overlap with the target. No length changes by itself. The panel tells it while the cut is
  set.
- S2 Chosen side (user, option a): "Cortar en la cara correcta": with the side chosen by hand and a whole target, the piece
  ends on the face that looks at it.
- S3 In documents of v1.17.4 only the lengths of trims with a chosen side that go through their target today change;
  everything else is the same (shapes, faces, links, lists), and what is made over a trim stays in its place.
- S4 Not marked: a face the user picked, and a piece that enters the hollow of an open profile.
- S5 Flip side works on a straight profile when Auto is in error. CHANGELOG: a project with the case changes, and how to
  tell.

- S6 (user, 2026-12-28, "si a todo") The panel selects by itself the profiles that ask for their side, so Flip side is
  enabled, only while no row is selected; it never changes nor removes a selection (rule in L10).
- S7 (user, same day) A straight piece whose axis enters a turned beam by its rounded edge ends on the beam, not in it (L9).
- S8 (user, same day) With a chosen side and a gap larger than the beam, the gap is measured from the face that looks at
  the piece. In documents of v1.17.4 only the cases of S7 and S8 change; CHANGELOG tells how to know them.

- S9 (Orquestador, 2026-12-28) A cut that was in error before S7 and would now be Valid inside a target of closed section
  stays in error. One that enters the hollow of an open profile stays Valid. A tube with sharp edges is not changed: count
  how many are like that in v1.17.4.

- S10 (user, 2026-12-28) A hole or a slot on the axis: "Que termine en la cara de afuera", as if it were not there, in saved
  projects too. Whole targets only: "siempre debe respetarse la cara que elijio el usuario", outside or
  inside. The hollow of an open profile stays as it is. With no outer face
  for certain (a cut or mitered beam, a cutout that leaves no wall there), an error, no guess. Straight and bent bodies, with
  Auto, a chosen side and a gap.

## Tasks
- T1 [S1-S5] route=inline; commit=see git log "extend-cut-through-target"
- T2 [S6] branch feat/extend-cut-selects-unclear, own PR. route=inline; commit=see git log "S6"
- T3 [S7, S8] branch fix/extend-cut-rounded-edge, own PR, after telling the Curvas session which functions it changes.
  route=inline; commit=see git log "S7"
- T4 [S9] branch fix/extend-cut-rounded-inside, own PR. route=inline; commit=see git log "S9"
- T5 [S10] branch feat/extend-cut-ignores-openings, own PR. route=inline; commit=see git log "S10"

## Log
- L1 Found while checking bent trims: a bar from 0 to 400 against a whole 50 mm beam centred at 180 was valid from 0 to 205,
  in v1.17.4 too. Cause: the face is seen from the end farthest from the target, and the end kept is then chosen again as
  the farthest from that face; near the middle they differ.
- L2 Sweep on 26.3, 700 random cuts (tube, UPN, angle, IPE, pipe, flat; turned, leaning, with a gap), 598 valid: 191 behind
  the face, all of them through the target; 317 in front and clear; 90 in front with an overlap, the piece in the hollow of an
  open profile (S4). In the 191, one of the two chosen sides went through too: hence S2.
- L3 RED 14 failures in 11 tests on 1.1.4 and 26.3. 39 documents made with v1.17.4, 1053 trims with holes, cutouts and miters
  over them, recomputed before and after, 5343 objects, same result on 1.1.4 and 26.3: none of the 639 trims that were clear
  changed; 97 of Auto are in error with their shape kept; 97 with a chosen side end on the near face (31 of them still
  touch a flange of an angle, as when that face is picked); the 220 others, in an open profile, are the same. Every hole is in
  its place, and only the lists of documents with a trim that changes differ.
- L4 (gentle-ai-verify, random cuts on 26.3 before and after): two blocking findings, fixed with their tests. A chosen side
  changed though the piece did not touch the target (a bar through an opening, a body already notched): both rules now ask
  for a real overlap (`_face_before`), besides going past the near face on the axis: a gap larger than a flange is S4. Flip side hid an error of something else, as a gap too large: it only goes on without
  a preview when Auto is the error. Left as they were: a chosen side against an open target, or one with an opening on the
  axis, may still touch it.
- L5 Another defect, on main too, not touched: when the axis enters the target by a rounded edge of a tube, no flat face
  is crossed there and the cut ends on the inner wall opposite, inside the target, with any KeepEnd.
- L6 CI: test_keep_end_geometry pinned the defect (Auto kept 0 to 260 through faces at 210 and 260). It was written in
  November to leave Auto as it was (odd/tasks/keep-end.md, S2 and L9, "los archivos existentes no cambian"); the decision of
  S1 is later and replaces it for this case only. The test asks for the error and both sides now.
- L7 (gentle-ai-verify, second pass on df66130: 1173 random cuts on 26.3 and 645 on stable): S3 holds, no cut that was clear
  changed. Blocking, fixed: with a whole target Flip side read the gap as 0, so it hid the error of a gap too large and did
  not go back to Auto (also R3-panel-gap of the native review). Fixed too: Flip side of another profile while one asks for
  its side, and the reason shown when a trim in error is edited (any error, Notch too). Known and left: the rounded edge of
  L5, also when the target has an opening on the axis; a chosen side on a leaning target may get longer.
- L8 Cycle on 26.3, the 39 documents: the 97 trims in error keep their shape, and so do the 167 holes, cutouts and miters over
  them, which are not in error, also saved and opened again; with a side chosen all of them are valid.
- L9 The defect of L5 measured on 1.1.4, for the user to decide; not touched. A 50x50x2 bar on X against a whole 50x50x2 beam
  across it, with 4 mm outer and 2 mm inner radii, turned 10 to 45 degrees on its own axis and moved from -34 to 34 mm in
  height. With a bar from 0 to 400 and the beam at 150, 13 of 175 positions are Valid and go into the beam or through it, the
  same with Auto, Start and End, sharing 700 to 1600 mm3 with it. Turned 45 degrees and 2 mm up: Auto gives 94.5 to 400 with
  the beam between 116.8 and 183.2 on the axis. Extending has it too: a bar from 0 to 100, turned 40 degrees and 4 mm down,
  ends at 197.6 with the beam between 116.7 and 179.3. **v1.17.4 gives the same numbers**. A beam not turned did
  not have it: past the flat of its face the cut is in error. A turned beam with sharp corners was not measured.
- L10 (S6) Three passes of gentle-ai-verify found ways of choosing rows the panel did not notice (99e957f, 4d19982, 330e2a0),
  so it stops guessing who chose them. Rule of the Orquestador, 2026-12-28: the panel selects only while no row is selected,
  and never changes nor removes a selection. Accepted: a profile that asks later is named by the error and selected by the
  user, and a selection stays when its profile no longer asks.
- L11 (S7) Only flat faces were looked for, so the first one behind a rounded edge was the inner wall opposite. When the
  axis enters by a cylinder, from its outer side, the face is the flat one beside it whose plane it crosses last: the one a
  sharp edge gives. (S8) `_face_before` no longer counts the gap when a side is chosen; Auto does as before, so a gap that
  keeps its piece clear is still no error. RED and GREEN on stable, 26.3 and weekly.
- L12 (S7, gentle-ai-verify on 08b618e) Two blocking findings, fixed with their tests. The walls of a slot on the rounded edge
  are beside it too: now the faces are those tangent to the edge, wherever it is broken. And a beam turned 45 degrees and
  centred on the bar has no flat face on the axis, which was an error before the edge was looked at. Saved documents, 360
  trims made with v1.17.4: 35 differ, all S7 or S8. A hole measured from the end that moves moves with it, and S8 may leave
  one without piece: told in CHANGELOG.
- L13 (S7, second pass on d79580b: 1047 straight setups, 9423 cuts, and 290 bent ones on 26.3; 85 on stable) Nothing changed
  but S7 and S8. Two more blocking findings, fixed with their tests: a toe rounded from one side to its end (angle 40x40x3)
  has no sharp edge, so it is cut as before; and with an opening on the axis Auto was Valid through the beam once its other
  side was found by a rounded edge: it asks for the side, as with a sharp one. Left: a gap that leaves nothing of the piece
  gives the raw text of Python or a sliver, the same as with the near face picked.
- L14 (S9) 13 of the 63 cuts of the last pass on #283: 12 with a side chosen and an opening on the axis, 1 on Auto with a gap
  larger than the wall. Rule: when the axis crosses no flat face, seen from the far end, which was the error before S7, a
  piece left inside a closed section gives that same error. Closed: no edge of the outline, taken as chords when it is
  curved, has material on both sides. Auto that asks for the side goes on asking.
- L15 (S8) Curvas found 8 trims of the 39 documents that #283 changes by 3 mm: a 4 mm gap to a 3 mm flange. The new length is
  right (4 mm of clearance, the same solid as with the near face picked). The 39 documents had not been compared again.
- L16 (S10) Only targets with a cutout or a drill hole under their trims take the new path. The section of the profile without
  openings gives the side; there must be wall before and after the opening along the beam, and some beside it. NoWallError
  is not swallowed where the other end of the piece would be taken instead. Reference: the same cut against the beam
  without its openings. 12 documents made with v1.17.4 (288 trims, openings of one or both sides, turned, leaning, rounded)
  and 100 drilled beams of 12 more: 340 cuts, 297 the same solid, 12 the same error, 30 in error where no wall is left, 1
  that touches the beam as it does without the hole. The 39 and 51 others: only trims to a target with openings change. Of those of v1.17.4, 75 were inside the
  beam; 56 were in error and are now right; 31 did not touch it, for a large gap or a thin bar, but were measured from the
  inner wall.
- L17 (S10) Native review of 6572b745: a bent piece on Auto was in error when the line of its other end missed the beam. Fixed:
  the missing wall still tells which end is the nearest, and only that end matters. Picked faces against 40 beams with
  openings on the axis, every flat face, side and three gaps: 6138 cuts, 3688 Valid, no difference from main.
- L18 (S10, stopped 2026-12-28 for 1.19.0) L16 and L17 tell the first version (6edc2610), which gentle-ai-verify refused: a thin
  bar that fits in the opening went through the beam, a hole chose the end of a centred beam, and trimmed or notched targets
  gave other results. The second one, in this branch, fills the openings for every step (`_openings`, `_seen_target`) and
  looks at the real beam only for the wall left (`_wall_around`). Not finished: no review, no verifier, and
  test_an_opening_that_reaches_the_cut_end fails for End (what it expects may be wrong). Rule of the Orquestador to go on: the
  least code; where it is not clear, an error with a message instead of more geometry; no rare cases nor new rounds of
  measures. Smallest way out, to be asked to the user: with an opening where the axis enters a whole target, an error that
  asks to pick the face. `extend-cut-openings-probe.py` compares random cuts with those against the beam without openings:
  copy it to tests/test_zzwide.py, put a seed for @S@, and run it alone.

