# Folded bars with bent members

Branch `feat/folded-bent` (base `e77f6e7e`). Stage 1 of 3: an open bar. Stage 2: holes and cutouts on the bends, laid out
too. Stage 3: closed frames. One PR per stage.

## Specs

- S1. "tambien tenemos que contemplar que una barra pude ser folderbar y ademas curvada". A Folded Bar takes bent pieces
  (a Profile over an arc or a tangent chain) with straight ones, folded at their straight ends: one folded solid and one
  straight unfolded solid. A bent piece can be anywhere in the bar: between two corners, at an end, next to another one.
- S2. Agreed scope: "Barra abierta: inglete y escalonada, curva en cualquier plano, desplegado, largo, lista de cortes e
  ID." The bend may be in the plane of the folds or in another one ("Puede ir en otro plano").
- S3. "Si hay un agujero sobre la curva, avisa y no la arma." Any cut on a bend (hole, cutout) is refused with a message
  that names the piece. Holes, cutouts and bevels on the straight runs of a bent piece work, folded and unfolded.
- S4. Too little straight between a fold and a bend is refused with a message that names the piece and says how much it
  needs, in the panel too: today's length check does not see it and a wrong solid came out without a warning.
- S5. A closed bar with a bent member is refused with a message (stage 3).
- S6. "las barras rectas que ya tenés guardadas den exactamente lo mismo que hoy": a chain of straight members gives the
  same shapes, length, properties and messages as main.
- S7. The developed length is that of the straight members and folds as today plus the bends on their neutral axis. The
  BOM, the cut list and the Piece Table show the factory bends of the bar (radius and angle, as for a bent piece), not the
  folds. Bars bent differently, or mirrored, never share an ID or a row.
- S8. Errors: panel open, fixed in the panel (OK disabled); no panel, the notification of FreeCAD; no new pop-ups.
  Messages translated (es) as the others.

## Design

- Straight chains go through `unfold` and `fold_bar` unchanged. A chain with bent members is split at its bends into
  straight sub-chains (straight members and the straight end runs of the bent ones, which hold every corner); the results
  are joined: folded, with the rest of each bent piece where it is; unfolded, with each straight run of its tip moved
  rigidly and each bend as its section along its developed length. Proven by the spike, L2.
- No new property on saved documents unless a spec needs it.

## Tasks

- T1 | S1-S6, S8 | chain, folded and unfolded solids, checks, Folded Bar object and panel | worker | pending
- T2 | S7, S8 | BOM, cut list, Piece Table, IDs, docs, CHANGELOG, translations | worker | pending
- T3 | S1-S8 | saved documents against main, independent verification, native review | verifier | pending

## Log

- L1 (2026-12-30). User: "Hola, veamos el tema de barra curbada y plegada". Asked what their pieces need: "Nada más,
  Agujeros o calados, Marco cerrado, Esquinas escalonadas"; the bend "Puede ir en otro plano"; "Sí, probala". After the
  spike and the three stages, on stage 1: "si".
- L2. Spike (`.freecad-test/curvas/spike_folded_bent.py` of the main checkout, not tracked): 192 bars (line-arc-line and S,
  40x3 square and 60x40x3, Miter, Stepped and tangent hinge, folds in and out of the plane of the bend, 45 to 120
  degrees) give one sound solid folded and unfolded, its volume that of its parts, on stable, 26.3 and weekly. On a 40 tube
  at 90 degrees 20 mm of straight work and 19 give a wrong solid without an error.
