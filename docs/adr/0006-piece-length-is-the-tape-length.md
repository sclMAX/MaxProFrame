---
title: 0006 — The length of a piece is its tape length
owner: sclMAX
sources:
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/create_bom.py
  - freecad/maxproframe/piece_table.py
  - odd/tasks/piece-table.md
verified: c87fbb4f
status: current
---

# 0006. The length of a piece is its tape length

- **Status:** accepted (confirmed by sclMAX, 2026-12-11); straight pieces only since
  [0009](0009-bent-piece-length-is-its-developed-length.md), which covers bent pieces and names the Folded Bar
- **Date:** 2026-11-10 (commits `815b883` and `fc170fd`)
- **Deciders:** the user, in `odd/tasks/piece-table.md` L8-L10 and L15
- **Affects:** [profiles](../features/profiles/README.md), [cuts](../features/cuts/README.md),
  [cutouts and holes](../features/cutouts-and-holes/README.md), [output](../features/output/README.md)

## Context

The new Piece Table showed 407.6 and 437.9 where the drawing dimensioned 399 and 429 (L8): `Length` was the
tip-to-tip extent of the piece along its axis. The user: "Lo que pasa que normalmente en un taller se mide un lado del
tubo con la cinta para cortarlo." (L9). `length_along_normal` only feeds the `Length` property; no geometry uses it
(L12).

## Decision

We will define the `Length` of a piece as the longest side measured along its axis: the longest straight edge of the
finished piece parallel to the axis, edges on one line measured together (`_utils.py:longest_side`,
`length_along_normal`; S6). Everywhere `Length` is read uses it: the Piece Table, the BOM, the Cut List and its stock
bars (L10, L12). A section with no straight edge along the axis (round tube or bar) keeps the tip-to-tip extent (L11).
The line FreeCAD leaves along a curved face is no such edge: a `Pipe`, a `Round Bar` and a custom section without a
straight side outside (round, oval, or curves that meet) are, on a straight path, always measured tip to tip
(`_utils.py:_is_round`).
Pieces that keep a length of their own (the tabs of a Tabs Interlock, the fingers at an End Miter corner) keep it
(`_utils.py:sets_its_length`, called first in `length_along_normal`).

Documents saved before this change get the new length when they open, without a recompute: `restore_length` runs in
`onDocumentRestored` of `Profile`, `TrimmedProfile`, `ExtrudedCutout` and `DrillHole`; a piece whose length cannot be
measured keeps the saved value (S7, L16, L18).

## Alternatives considered

| Option | Why not |
|---|---|
| Longest side in the Piece Table only | The user chose "Cambiar en todos lados" (L10) |
| Both lengths in the Piece Table | The user chose "Cambiar en todos lados" (L10) |
| Leave saved documents as they are ("Dejarlo como está") | The user chose "Actualizar al abrir" (L15) |

## Consequences

- **Good:** BOM, Cut List and Piece Table match what the shop measures; reopening an old project gives the same
  numbers as a new one.
- **Bad:** opening costs about 2.7 ms more per piece (L19).
- **Bad:** BOM, Cut List and Piece Table sheets already in a document hold plain values and keep the old numbers
  until made or refreshed again (L19).
- **Follow-ups:** stock bar fitting does not add the ~w·tan(a) waste of the first parallelogram cut in a bar
  (advisory in L14).
