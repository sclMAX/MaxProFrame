# Bent pieces: Unfold Bar, K-factor and its calculator
A bent piece gives its straight bar, and its cut length takes a correction each shop measures on its own bender. One
branch and PR for each step; T0 in feat/unfold-bent-piece, from main 00474865 (PR #324, folded bars with bent members).

## Specs
- S1 K-factor (L2, L10): "podriamos usar un factor K para la curva (despues de todo es similar a un pliegue)" -> a bent
  profile has a K-factor, 0.5 by default. Each bend counts as angle x (R + (K - 0.5) x H): R is its radius on the axis
  through the centroid, H the depth of the section in the plane of that bend, from its inner side to its outer one. 0.5 is
  the axis through the centroid with any section, as today to the last digit: no existing project changes. In a section
  that is symmetric this is the usual angle x (inner radius + K x H).
- S2 Any machine (L3): "debemos pensar una solucion agnostica de que maquina se usa" -> no table of machines, no suggested
  value, no DIN 6935 (it is for sheet). The value comes from a test bend of the user.
- S3 Accepted proposal (L4): it changes only the length to cut and what comes from it (BOM, cut list, stock bars, price),
  never the drawn solid; the straight bar of S5 follows it. One K for each piece. K may be under 0: a large radius with much stretch gives it. Pieces with
  another K are cut to another length: they share neither ID nor row.
- S4 Calculator (L4, L6): "ademas podriamos tener una calculadora de K", from what is easy to measure in the shop: "medir
  con una cinta el exterior del caño sobre la cara curvada". In the panel, next to the field, from a test piece with square
  ends: the length cut, the length of the outer face by tape from tip to tip, and the sum of the angles of its bends (90
  degrees by default). The depth H comes from the profile. K = 1 - (outer - cut) / (angle in radians x H). The radius is not
  asked: it cancels out. The value is good for that tube and that radius, and the tutorial says so.
- S5 Unfold Bar (L8): "Unfolderbar deberia serbir tambien para las barras curvadas?" -> the command also takes a bent piece
  that is in no Folded Bar, and makes the straight bar to cut: its holes, cutouts and end cuts in their place, to export or
  to draw. Accepted proposal (L8): the
  lists do not count the straight bar again; with a K-factor the bends, and what comes after them, go by it, and the
  tutorial says to set it before sending the bar to a laser.
- S6 Holes and cutouts on a bend (L9): on the straight bar they have the shape they are drawn with, not one made up for the
  bending: "Un agujero redondo se corta redondo, con el centro en su lugar." The center goes by its distance along the bend
  on the axis of the length, and keeps its place across the section. The layout is a function on a leg or stretch, not tied
  to the command: folded bars with bent members reuse it later (they refuse such a hole today, and go on doing so in T0).

## Tasks
- T0 [S5, S6] Unfold Bar of a bent piece, with the nominal lengths. First: it is of use by itself. route=worker;
  commit b2246195 [x]
- T1 [S1, S2, S3, S5] property, length, straight bar, lists, IDs, describe and scripting; ADR that amends 0009 ("no K-factor").
  route=worker, the ADR by the parent; commit "feat(profiles): K-factor of bent pieces" [x]
- T2 [S1, S3] field in Create / Edit Profile, translations, tutorial with the test bend.
  route=worker, texts and docs by the parent [x]
- T3 [S4] calculator in the panel. route=worker, with T2 [x]

## Checks to write first
- Example of the forum (L1), tube 20 deep (read off the drawing, asked): straights 200, 200, 200, two bends of 90 degrees,
  outer radius 100: 882.74 mm without K, 874.16 mm with K = 0.3634.
- Calculator, H 20: cut 537.08, outer 557.08, 90 degrees -> K = 0.3634; the U of L1, cut 874.16, outer 914.16, 180 degrees
  -> the same; cut 541.37, outer 557.08, 90 degrees -> K = 0.5.
- Unfold Bar, the U of L1 with its three holes in the middle of the straights: 882.74 long with the holes at 100, 441.37 and
  782.74 mm; with K = 0.3634, 874.16 long and at 100, 437.08 and 774.16.
- Unfold Bar, a round hole of 10 through the flat sides in the middle of the first bend of that U, on the axis: at 270.69 mm,
  round, of 10.
- K = 0.3634 and a round hole in the middle of the first bend: on the straight bar at 268.54 mm.
- Tube 40 x 20 bent flat and on edge in one piece: each bend takes its own H.
- K = 0.5: every length, price, ID, list and straight bar exactly as before, in new and in saved documents.

## Design (L10)
- What K adds to the length of a piece is the sum over its bends of angle x (K - 0.5) x H. It is worked out in one place
  and added to Length and ProfileLength, bevels, miters and trims included; to the leg of each bend in the straight bar
  (Unfold Bar and Folded Bars, so DevelopedLength too); and so to stock bars, price and weight by length.
- It never moves what is drawn: solids, OffsetA and OffsetB, the place of holes and cutouts, the distances of describe.
  On the straight bar a cut on a bend goes to the same part of its length.
- A K-factor that leaves a bend without length is an error that names the piece.
- Panel (T2, T3): the field is in Create Profile and in Edit Profile, only for a piece that is bent, next to Curved path,
  and belongs to each piece of the list like its offsets. It always starts at 0.5: a K remembered from another tube would
  cut this one wrong without a word. The calculator opens under it in the panel, not in a window (ADR 0013): length cut,
  outer face by tape, total angle (90), the K it gives, and a button that puts it in the field. H and e are those of the
  first bend of the piece. Lengths in the unit of the user (ADR 0011).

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
- L6 (user): "Para calcular el k me parece mas facil (en el taller) medir con una cinta el exterior del caño sobre la cara
  curvada, que opinas?" Replaces the first idea, two outside sizes with a square, which needed the radius and 90 degrees.
  The 20 mm of L1 are this same difference, outer less cut. Several bends in the test piece share the error of the tape.
- L7 (session of the folded bars, about PR #324; read, not checked here): radius x angle is worked out in two places,
  bent_axis.bent_axis and Profile._bent_shape. Stretch.length and Stretch.radius also place things (frame_at, distance_of,
  holes): K must not go there. For a bar the place is the length to cut of a bent Leg (folded_bent.bent_segment, unfold_bent);
  check BentSegment.length and path_points too. Its next PR, fix/mirrored-folded-bars, compares bars by DevelopedLength, so
  K tells their IDs apart by itself. T1 starts after both.
- L8 (user): "Unfolderbar deberia serbir tambien para las barras curvadas?", and "si" to the proposal in S5 and the order: PR
  #324, fix/mirrored-folded-bars, T0, T1 and T2, T3. Read in PR #324, not tried: unfold_bent lays the bends out along a
  chain; the command takes only a Folded Bar (UnfoldBarCommand.IsActive).
- L9 (user, asked how the holes on a bend come out on the straight bar): "Con la forma dibujada, bien ubicados". The user also
  wants them done here for the single piece, and reused by the folded bars afterwards (told by the session of folded bars).
- L10 (parent, to close what was open): "empty" would need a second property, as 0 and less are values a shop can measure.
  Measured from the centroid, 0.5 is today's length with any section, also an angle or a C, and needs none. The calculator
  goes the same way: with e from the centroid to the outer side, K = 0.5 + e / H - (outer - cut) / (angle in radians x H),
  which is the formula of S4 when e = H / 2.
- L11 (T0): tried by the user in FreeCAD, "si todo ok". PR #326.
- L12 (2026-12-30, doubters, post 21 of the forum): the 20 mm are "a specific setting for this machine, tailored to a
  particular tube with specific parameters. Under different conditions, all these values would change."; in proportion to
  the angle "Most likely, yes (we typically bend at 90 degrees)"; "Holes (and other cutouts) are created using a laser
  cutting machine prior to the bending process."; and "one of the available settings could be a fully manual mode". They
  test after the holidays. Answered in post 22.
- L13 (T1 to T3): tried by the user in FreeCAD with the U: "Medidas OK :)".
