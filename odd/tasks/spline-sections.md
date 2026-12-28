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
