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
  Since stage 3 (S9) it folds.
- S6. "las barras rectas que ya tenés guardadas den exactamente lo mismo que hoy": a chain of straight members gives the
  same shapes, length, properties and messages as main.
- S7. The developed length is that of the straight members and folds as today plus the bends on their neutral axis. The
  BOM, the cut list and the Piece Table show the factory bends of the bar (radius and angle, as for a bent piece), not the
  folds. Bars bent differently, or mirrored, never share an ID or a row.
- S8. Errors: panel open, fixed in the panel (OK disabled); no panel, the notification of FreeCAD; no new pop-ups.
  Messages translated (es) as the others.

- S9 (stage 3, L11). A closed frame with bent tubes folds as one of straight tubes does: one corner stays open, at the tips
  the pieces have there (their End Miter or Extend / Cut), and every other corner folds. "Remove" on a corner opens the frame
  there. The frame of the user has two bent pieces that meet at BOTH corners, so its two corners have the same two pieces:
  each can be the open one, a trim at the open one stays, and one at the folded one is refused with the message of today.
- S10. A Stepped open corner in a frame with a bent tube is refused with a message; Miter works. A later step if asked for.

- S11 (stage 2, L13). A hole or cutout on a bend of a bent tube of a Folded Bar is made: folded, where the piece has it;
  unfolded, as Unfold Bar lays out that of a single bent piece (`unfolded_bent.lay_out`; odd/tasks/bend-k-factor.md, S6: "Un
  agujero redondo se corta redondo, con el centro en su lugar."). What that refuses for a single piece is refused here with
  the same messages. Replaces the refusal of S3. Bars without a cut on a bend stay as they are.

- S12 (L15). In a closed frame of two pieces that meet at both corners, an End Miter of one against the other cuts both ends of
  each. In its Folded Bar the miter goes at the open corner only, with its gap, and the fold stays as it is: "HAgo el plegado
  (esquina superior izquierda), luego aplico un bisel con 1mm de gap en la esquina inferior derecha, se rompre el plegado". The
  same with the miter made before folding, and with Extend / Cut at the open corner, from the bar and from its tubes. Never a
  Valid bar with its fold cut.

- S13 (L17). In a closed frame of two pieces, the Folded Bar panel folds the corner nearest the click on either piece, clicked
  with the panel open or before it. Without a click the order says it, as before.

## Design

- One trim that cuts at both corners (an End Miter) is one the bar takes at the open corner and leaves out at the fold, where
  the fold makes the joint; the panel does not ask to delete it. A trim at the fold only is refused as before.

- A cut that touches a bend is cut whole at the end, with its own tool: in place in the folded bar and laid out in the
  unfolded one. The straight runs carry only the cuts that touch no bend, as now, so none is cut twice in two places.

- Two pieces that meet twice: no new property. The frame opens at end 0 of the piece of the lower Name when that one is
  first in the bar, and at the other corner when the other piece is first; opening the other corner swaps them. Which corner a
  trim cuts is told by what it takes off or adds: nearer the open point or the folded one.

- Straight chains go through `unfold` and `fold_bar` unchanged. A chain with bent members is split at its bends into
  straight sub-chains (straight members and the straight end runs of the bent ones, which hold every corner); the results
  are joined: folded, with the rest of each bent piece where it is; unfolded, with each straight run of its tip moved
  rigidly and each bend as its section along its developed length. Proven by the spike, L2.
- No new property on saved documents unless a spec needs it.

## Tasks

- T1 | S1-S6, S8 | chain, folded and unfolded solids, checks, Folded Bar object and panel | worker | done (commit with this line)
- T2 | S7, S8 | BOM, cut list, Piece Table, IDs, docs, CHANGELOG, translations; Fingers next to a bend | worker | done (commit with this line)
- T3 | S1-S8 | saved documents against main, independent verification, native review | verifier | done, but the native review

- T4 | L8 | own ID and row for mirrored straight bars, and for those with other holes; branch `fix/mirrored-folded-bars` | inline |
  done

- T5 | S9, S10 | closed frames with bent tubes; branch `feat/closed-bent-frames` | worker | done

- T6 | S11 | holes and cutouts on a bend; branch `feat/folded-bend-holes` | worker | done

- T7 | S12 | miter and Extend / Cut on closed frames of two pieces; branch `fix/frame-miter-open-corner` | worker | done

- T8 | S13 | branch `fix/fold-clicked-corner` | inline | done

## Log

- L1 (2026-12-30). User: "Hola, veamos el tema de barra curbada y plegada". Asked what their pieces need: "Nada más,
  Agujeros o calados, Marco cerrado, Esquinas escalonadas"; the bend "Puede ir en otro plano"; "Sí, probala". After the
  spike and the three stages, on stage 1: "si".
- L2. Spike (`.freecad-test/curvas/spike_folded_bent.py` of the main checkout, not tracked): 192 bars (line-arc-line and S,
  40x3 square and 60x40x3, Miter, Stepped and tangent hinge, folds in and out of the plane of the bend, 45 to 120
  degrees) give one sound solid folded and unfolded, its volume that of its parts, on stable, 26.3 and weekly. On a 40 tube
  at 90 degrees 20 mm of straight work and 19 give a wrong solid without an error.
- L3 (T1). `folded_bent.py`; 24 tests, and the existing suites of folded bars and chains, green on stable and 26.3. OffsetA
  and OffsetB of a bent piece work as on a straight tube: they move a free end only. A bevel of the profile counts at a
  free end and not at a fold. S4 asks for what the corner takes off the tube, 20 mm on a 40 tube at 90 degrees. A bar that
  goes through itself is found when it is folded, so the panel says it after the preview. `create_interlock_tool.py` reads
  the direction of the whole segment at a corner: with a bent piece it must read that of its end run (T2).
- L4. PR #321 (another session) also changes create_bom.py, the catalogs, CHANGELOG and docs: merge main once it is in; .qm
  conflicts are solved by building them again from the .ts.
- L5 (T2). 14 tests more; the suites of lists, IDs, interlocks, folded bars and translations green on stable and 26.3. OCC
  never ended merging the faces of some unfolded bars with two bent pieces (12 of 40): `_refine_flat`. Mirrored STRAIGHT
  folded bars share an ID and a row, as on main (S6). Limit: an arc drawn as two edges gets another ID than in one edge.
- L6 (2026-12-30). User: "ok Ojo con la sobreingenieria :)". T3 is one comparison of saved documents and one verification;
  far-fetched cases are noted in one line, no code.
- L7 (T3). 13 documents of straight folded bars made with main and 8 of bent pieces: 978 records (shapes, faces, lengths,
  IDs, lists; opened and recomputed) without a difference against main on stable and on 26.3. gentle-ai-verify on f3061eda:
  nothing blocks, S1-S8 met; 210 tests on weekly. Noted: a bar in error leaves its Unfolded Bar Valid with its old solid;
  `folded_bar.py` is as on main.
- L8 (2026-12-30). User, "si" to a separate PR after this one: straight folded bars that are mirror images, or differ in
  their holes, get their own ID and row.
- L9 (PR #324). The first CI run went past its 720 s in one stable and one weekly shard: no test hung, the new ones take some
  400 s in all and the shards did not know it. Repeated cases taken out, their seconds added to `ci/slow_tests.json`.
- L10 (T4). PR #324 merged as 00474865; its CI had one crash of Qt in the End Miter panel test, of the known family, and passed
  when run again. T4: every Folded Bar is compared by `BarShape`; the branch of bars without a solid is gone.
- L11 (2026-12-30). User, with a picture of a frame of two bent 80x40x3 pieces, butt joints by Extend / Cut at both corners:
  "porque no funciona?". To starting stage 3 with it as the test: "/home/max/Documentos/FreeCad/Prueba_Curba.FCStd , hay otro
  agente trabajando en el repo ojo con eso". A copy is in `.freecad-test/curvas/max` of the main checkout.
- L12 (T5). The frame of the user folds at either corner: one solid folded and one unfolded, 2618.36 mm, as by hand; the BOM and
  the cut list show its two bends. 357 tests of folded bars, interlocks and Extend / Cut on stable and 26.3. Not handled, one
  line each: Flip side that moves a cut to the fold; Fingers when the frame is opened at the other corner; a trim that lost
  its target cannot be edited (as on main).
- L13 (2026-12-30). User, on who lays out the holes of a bend: "La otra sesión", for the single piece, reused here. It is in main
  with PR #326. Stage 3 merged with PR #327 (a393a301).
- L14 (T6). On top of `feat/bend-k-factor`, which goes to main first: `laid_tools` of `unfolded_bent.py` serves both. 311 tests on
  stable and 26.3. A cut on a bend that reaches a fold is refused. Limit: it is measured on the straight bar; the folded
  drawing of a cut that ends within a few mm of a fold may be slightly off, the bar to cut is right.
- L15 (2026-12-30). User, through the other session, on their frame: "HAgo el plegado (esquina superior izquierda), luego aplico un
  bisel con 1mm de gap en la esquina inferior derecha, se rompre el plegado"; "para la release falta el marco cerrado con curva
  plegado y bisel o extend/cut". Measured by that session: each miter takes 5395.9 mm3 at both ends; the bar and its Unfolded Bar
  stay Valid, 2656.94 mm instead of 2618.36, without the key and the bend. The release waits for it.
- L16 (T7). On the part of the user (2618.359 mm without trims): with the miter, made before or after folding, 2656.945 with gap 1
  (+2 x 20 - sqrt 2: the tips go on to the outer corner) and 2654.116 with gap 3; with the butt joint 2618.359; the fold is the
  same in all. So the length L15 gives was right and the fold was not. Also in a U closed by a straight tube. Not handled: a
  hole made after the miter inside what it takes at the fold. Frames of three or more tubes mitered at a fold after folding
  stay as on main (finding 1 of docs/features/folded-bars/states.md).
- L17 (2026-12-30). User, trying the release: "si hago click en la esquina inferior derecha con FOlder se hace el pliegue en la
  esquina superior izquierda".
