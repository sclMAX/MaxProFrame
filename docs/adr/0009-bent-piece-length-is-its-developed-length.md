---
title: 0009 — The length of a bent piece is its developed length
owner: sclMAX
sources:
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/create_bom.py
  - odd/tasks/curved-profiles.md
verified: 5027b899
status: current
---

# 0009. The length of a bent piece is its developed length

- **Status:** accepted; since [0014](0014-the-k-factor-of-a-bent-piece-comes-from-the-shop.md) a K-factor corrects it
- **Date:** 2026-12-26 (commits `6c7c717c` and `f5247a65`; released in 1.18.0)
- **Deciders:** the user, in `odd/tasks/curved-profiles.md` L2 and L42; the axis it is measured on, the development
  session (L4)
- **Affects:** [profiles](../features/profiles/README.md), [cuts](../features/cuts/README.md),
  [cutouts and holes](../features/cutouts-and-holes/README.md), [output](../features/output/README.md)

## Context

[ADR 0006](0006-piece-length-is-the-tape-length.md) defines `Length` as the longest straight edge of the finished piece
along its axis. A [bent piece](../glossary.md#bent-piece) has no single straight axis, and its longest straight edge is
only one of its straights: that number would cut the bar short. The shop cuts a straight bar and bends it afterwards, so
the length it needs is that of the bar before bending.

## Decision

We will define the `Length` of a bent piece as the length of the straight bar it is cut from, before it is bent. 0006
still rules every straight piece.

- **Square ends:** the developed length, the sum of its straights and bends (L2: "el desarrollado por el eje neutro").
  It includes the straight ends when the chain is one piece; made as one piece per edge, each piece has its own length
  (S3, S4).
- **Neutral axis:** the line through the centroid of the section, with no K-factor (L4). The sketch edge is not always on
  it: anchors and offsets move the section, and the radius is corrected for that. `OffsetA` and `OffsetB` are measured on
  the same axis.
- **Ends cut at an angle:** the longest side of that straight bar with its bevels, miters and trims, as in 0006; tip to
  tip for a section without corners. `ProfileLength` stays the developed length of the profile, without them.
- **Nominal:** no allowance for springback or elongation, which stay with the shop (L2: "Por ahora nominal (el springback
  que o manejen en fabrica)").

The BOM, the Cut List with its stock bars, the Piece Table and the comparison of identical pieces use it. The lists add
the radius, on the neutral axis, and the angle of each bend.

Code: `_utils.py:length_along_normal`, `profile.py:Profile._bent_shape`. The rule for each case is in
[profiles data](../features/profiles/data.md#length).

A Folded Bar is not a bent piece: its tubes are cut and folded at a corner, its bends do use a K-factor
([folded bars](../features/folded-bars/data.md)), and its length is `DevelopedLength`. A tube of it that is bent
counts there with its bends measured as this ADR says.

## Alternatives considered

| Option | Why not |
|---|---|
| Follow 0006, or measure the chord between the ends | It is not the bar to cut. Before this, an arc gave a straight bar as long as its chord, without a warning (L5) |
| A K-factor, or an allowance for springback | The user chose nominal geometry for the first version (L2, S6) |

## Consequences

- **Good:** the length in the lists is the one to mark on the bar, and stock bars are filled with what each piece takes.
- **Good:** holes, cutouts and bends are placed by the same axis, so their distances add up to the length.
- **Bad:** `Length` cannot be measured on the finished solid of a bent piece; code that needs it reads the property.
- **Bad:** where the real neutral axis moves in the bend, the bar comes out longer or shorter than the shop needs, and
  nothing says so.
- **Follow-ups:** none decided. Bending limits of the shop, such as a minimum radius, were left out of the first version
  (S5).
