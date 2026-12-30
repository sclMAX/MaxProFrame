# K-factor for bent pieces, with a calculator
The cut length of a bent piece takes a correction each shop measures on its own bender. Branch feat/bend-k-factor.
Status: planned. Starts when feat/folded-bent (folded bars with bent members) is in main: it changes the same measure.

## Specs
- S1 K-factor (L2): "podriamos usar un factor K para la curva (despues de todo es similar a un pliegue)" -> a bent profile
  has a K-factor: each bend counts as angle x (inner radius + K x depth of the section in the plane of the bend). Empty, the
  default, measures on the axis through the centroid, as today: no existing project changes.
- S2 Any machine (L3): "debemos pensar una solucion agnostica de que maquina se usa" -> no table of machines, no suggested
  value, no DIN 6935 (it is for sheet). The value comes from a test bend of the user.
- S3 Accepted proposal (L4): it changes only the length to cut and what comes from it (BOM, cut list, stock bars, price),
  never the drawn solid. One K for each piece. K may be under 0: a large radius with much stretch gives it. Pieces with
  another K are cut to another length: they share neither ID nor row. The place of the holes on the straight bar is left
  for later.
- S4 Calculator (L4): "ademas podriamos tener una calculadora de K" -> in the panel, next to the field: from one test bend
  of 90 degrees, the length cut and the two outside sizes give K. With R on the center line, H the depth, Ro = R + H/2 and
  Ri = R - H/2: arc = cut - (A - Ro) - (B - Ro); K = (arc / (pi/2) - Ri) / H.

## Tasks
- T1 [S1, S2, S3] property, length, lists, IDs, describe and scripting; ADR that amends 0009 ("no K-factor") [ ]
- T2 [S1, S3] field in Create / Edit Profile, translations, tutorial with the test bend [ ]
- T3 [S4] calculator in the panel [ ]

## Checks to write first
- Example of the forum (L1), tube 20 deep (read off the drawing, asked): straights 200, 200, 200, two bends of 90 degrees,
  outer radius 100: 882.74 mm without K, 874.16 mm with K = 0.3634.
- Calculator: cut 537.08, outside 300 and 300, R 90, H 20 -> K = 0.3634; cut 541.37 -> K = 0.5.
- K empty: every length, ID and list as before.

## Open
- Section that is not symmetric (angle, C): from which side the depth is measured, and what K gives the centroid.
- OffsetA and OffsetB on an end that is a bend, measured on the neutral axis today.
- A profile extended whole along its bend by a trim, and the bent members of a folded bar: they read the same length.

## Log
- L1 (2026-12-30, doubters, https://forum.freecad.org/t/97874/19): "Generally, when bending pipes, the metal stretches at
  the bend points by a variable amount, which depends on a number of factors. Ultimately, the workpiece needs to be shorter
  by the total sum of all these stretches." Their U: "200 + 157.08 - 20 + 200 + 157.08 - 20 + 200 = 874.16 mm", with the
  arc on the outer side. Answered in post 20 with five questions; their answer checks the formula, the work does not wait.
- L2 (user): "Para analizar el caso, podriamos usar un factor K para la curva (despues de todo es similar a un pliegue) que
  opinas? pros contras?"
- L3 (user): "No podemos depender de la maquina de un usuario, debemos pensar una solucion agnostica de que maquina se usa,
  que opinas?"
- L4 (user, to the proposal in S2 and S3): "SI, ademas podriamos tener una calculadora de K que opinas?"
- L5 (measure): 1 mm of error in the test changes K by 0.032 with a tube of 20 and 0.016 with one of 40.
