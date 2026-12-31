---
title: 0014 — The K-factor of a bent piece comes from the shop
owner: sclMAX
sources:
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/folded_bent.py
  - freecad/maxproframe/unfolded_bent.py
  - freecad/maxproframe/populate_ids.py
  - freecad/maxproframe/create_profiles_tool.py
  - odd/tasks/bend-k-factor.md
verified: 5027b899
status: current
---

# 0014. The K-factor of a bent piece comes from the shop

- **Status:** accepted
- **Date:** 2026-12-30
- **Deciders:** the user, in `odd/tasks/bend-k-factor.md` L2 to L6; where K is measured from, the development session
  (L10)
- **Affects:** [profiles](../features/profiles/README.md), [output](../features/output/README.md),
  [folded bars](../features/folded-bars/README.md); amends [0009](0009-bent-piece-length-is-its-developed-length.md), which
  had no K-factor

## Context

A bending machine stretches the metal, so a bar cut to the length of the axis through the centroid comes out long, and the
holes after a bend shift. A user of the forum gave an example of 8.6 mm on a U with two bends (L1), and said that the
stretch is a setting of one machine for one tube: "Under different conditions, all these values would change" (L12).

## Decision

We will take the correction from the user, as a K-factor on each bent piece, and never work it out or suggest it: "No
podemos depender de la maquina de un usuario, debemos pensar una solucion agnostica de que maquina se usa" (L3).

- **Meaning:** each bend is cut angle x (K - 0.5) x H longer than the axis through the centroid, H the depth of the section
  in the plane of that bend. In a symmetric section this is the usual angle x (inner radius + K x H).
- **0.5 is the default:** the length of 0009, with any section. A new piece always starts there, and the last value is not
  remembered: that of another tube would cut this one wrong without a word.
- **Only the length to cut changes**, with the lists, the price, the IDs and the straight bar of Unfold Bar and of Folded
  Bars. The solid, its holes and its ends stay as drawn.
- **The calculator** works it out from one test piece: length cut, length of the outer face by tape, total angle. "me
  parece mas facil (en el taller) medir con una cinta el exterior del caño sobre la cara curvada" (L6).

Code: `profile_chain.py:Run.cut_gain`, the one place that adds it, and `Run.measured_k`.

## Alternatives considered

| Option | Why not |
|---|---|
| The automatic K-factor of folded corners (DIN 6935) | It is for the wall of a sheet, not for a tube through a bending machine (S2) |
| Tables of machines, or a suggested value | The user wants a solution that does not depend on the machine (L3) |
| Empty instead of 0.5 | It needs a second property: 0 and less are values a shop can measure (L10) |
| Two outside sizes with a square in the calculator | It needed the radius and a bend of 90 degrees; the tape needs neither (L6) |

## Consequences

- **Good:** any machine is one number, measured with a tape, and no existing project changes.
- **Bad:** it is good for one tube and one radius: another one needs its own test, and nothing tells the user so but the
  panel and the tutorial.
- **Bad:** a piece has one K, so with bends of very different radii it is an approximation.
- **Bad:** 1 mm of error in the test changes K by 0.03 with a tube of 20 mm and a bend of 90 degrees (L5).
- **Follow-ups:** the measures the forum user offered to take (L12).
