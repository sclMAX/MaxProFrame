# Sections of your own drawn with splines

End Miters of a custom section drawn as a spline come out wrong and Valid. For 1.19.0, in a draft: nothing enters `main` before 1.18.0 is published. Branch `fix/spline-sections`.

## Specs

- S1. "Max aprobó A y B para la 1.19.0: preparalos en borrador, con las secciones de líneas y arcos idénticas (también las de catálogo) y documentos de v1.17.4."
- S2. A: "usar la seccion exacta de la pieza": the end of a piece is prolonged with its own section, not with the curve a slice of its body gives.
- S3. B: "al leer la seccion, pasar a linea o arco los tramos de spline que lo son."

## Tasks

- [ ] T1. A and B, tests first (S1, S2, S3). Route: gentle-ai-worker.
- [ ] T2. Independent verification with documents of v1.17.4, native review, draft PR (S1).

## Log

- L1 (2026-12-28, the Orquestador): "Max aprobó A y B para la 1.19.0: preparalos en borrador, con las secciones de líneas y arcos idénticas (también las de catálogo) y documentos de v1.17.4."
- L2 (measured on main 90022e2 and v1.17.4, FreeCAD 1.1.4 and 26.3): a slot of 50 x 20 (two lines of 30 and two half circles of radius 10) joined in one BSpline, in a frame of 400 with four End Miters: pieces of 552.92, 400, 400 and 476.47 for 430, all Valid, volume 303074 to 499827 for 365664. The same in lines and arcs is right. A rounded rectangle joined in one spline is wrong too; a D and a rectangle, less (volume -1.4 % at most). A circle and an ellipse as splines: 0.2 % more volume, 0.4 mm more at each tip. `miter_geometry.py:_slice` cuts the body to get the section that prolongs the end: with splines OCC gives an approximated curve (up to 0.005 mm off, corners rounded) that does not coincide with the body, and the booleans fail.
- L3 (throwaway prototype of A: the wires of the square end face, moved, instead of the slice): the slot goes to 0.6 % of volume, the rectangle to -1.4 %; the circle and the ellipse do not change. Splitting the spline at its corners alone changes nothing. B was not tried.
- L4 (limits of #291, 3ad7fe7, accepted): a curved outline with a stretch of spline shorter than about 0.04 mm keeps the length it had; a slot in one spline beveled at 45 says 285 where its side is 315, since it has straight sides and keeps main's length. B should correct the second one.
- L5 (2026-12-28, the worker, uncommitted): T1 built, S1-S3.
  - B: `custom_section_geometry.py:exact_wires`, used by `build_custom_section_face` (straight and bent pieces, previews, library) and by `_is_round`. A spline is cut only at the knots where its curvature can jump (multiplicity of at least its degree less one), so a smooth curve of many points is not taken for small arcs. Tolerance: `STRAIGHT_TOLERANCE`, 1e-5 mm, the one that already tells a straight stretch; FreeCAD writes an arc as a spline up to 1e-7 mm off, and 1e-6 leaves little room.
  - Second cause, not in L2: the box FreeCAD gives a spline goes by its poles (a circle of 40 measured 40.75), so the piece was placed off its path. That was the 0.4 mm at the tips of the circle and the ellipse. `section_box` measures it; sections without splines keep `BoundBox`.
  - A stays (`miter_geometry.py:_end_wires`), for true splines only. With B and without A nothing fails, but the prolonged end is not exact: the section of a teardrop 0.05 % larger there, 0 with A; `Shape.Volume` of an extended ellipse 0.16 % less, 4e-7 with A (that one is FreeCAD's sum, not the solid; an ellipse that is no spline still has it, S1). With both ends of the piece beveled there is no square end to take it from: the slice stays.
  - Frame of 400 with four End Miters, FreeCAD 1.1.4 without window, length and volume, main -> now: slot 400, 303008 -> 430, 365664; rounded rectangle 360.2 and 400, 324473 to 394628 -> 450, 391416; D 379.69, 243651 -> 380, 249428; rectangle 440, 324412 -> 440, 320000; circle 440.75, 503600 -> 440, 502655; ellipse 440.74, 251791 -> 440, 251327. The slot in one spline beveled at 45 says 315 wherever its spline starts (285 or 315 before).
  - S1: 143 pieces without splines (six outlines, a bore, a split side, five catalog families; square, mitered, beveled, bent, extended) have the same length, width, volume and vertices to the last digit, and the same number of names, on main and here (1.1.4).
  - Saved on main and opened here (1.1.4 and 26.3): nothing changes until a recompute. Then the pieces get the figures above and move up to 0.4 mm to sit on their path. A trim that ends on an end face finds it again under its new name, same place. A cutout linked to any face of a section that changes, its ends too, turns invalid ("no longer has the face ?Face1") and keeps its old shape: it has to be picked again. None ended Valid elsewhere. Those of an ellipse stay Valid. Drill Hole and documents of v1.17.4 were not measured (T2).
  - Limits: arcs written as cubic Béziers (SVG) are further than 1e-5 and stay splines; so does a straight run inside a smooth curve without a jump of curvature. A face of a section of yours that is an ellipse, or has true splines, keeps FreeCAD's own error of volume.
  - Runs: 14 new tests; on main (1.1.4) 10 of the first 13 failed for their reason and 2 for mistakes in them, corrected; with the final text the 5 of the outline that ask for a change fail there, and those of sections without splines and of the untouched drawing pass, as they must. The frames were not run again on main with their final text. The spline, tape length and restore modules, and 24 more of sections, DXF, End Miter, miters and bevels: 276 tests OK on 1.1.4, 26.3 and weekly. The bent modules did not end: all together pass 900 s; ten of them passed on 1.1.4 before the time ran out, and none ran on 26.3 or weekly.
