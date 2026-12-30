# End Miter at the clicked corner

Branch `feat/miter-clicked-corner`, on top of `fix/frame-miter-open-corner` (PR #331). The next release waits for it.

## Specs

- S1. "Lo que pasa es que al aplicar un inglete toma las 2 puntas de los 2 perfiles, el inglete deberia aplicarse solo a la
  esquina mas cerana al click de seleccion (como hacemos con el Plegar". Two pieces that meet at both of their ends (two bent
  pieces, or a bent U and the tube that closes it) are mitered in the End Miter panel only at the corner nearest the click.
- S2. The other corner can be mitered too, with a second End Miter clicked there; each has its own Extend and Gap.
- S3. A pair picked without a point (the tree, a script without one) is mitered at both corners, as today; when a Folded Bar
  folds the pair, only at its open corner.
- S4. An End Miter at a corner that a Folded Bar folds, clicked there, is refused in the panel with a message, as Extend / Cut
  does: today the fold comes out cut without a word, also in frames of three or more straight tubes.
- S5. The miters of saved projects give the same shapes as today, and are edited without a change of corner.
- S6. Errors in the panel, OK disabled; messages translated (es, ru).

## Tasks

- T1 | S1-S6 | worker | done

## Log

- L1 (2026-12-30). Asked whether End Miter should refuse a folded corner of a frame of three or more tubes, as Extend / Cut
  does, the user: "Lo que pasa es que al aplicar un inglete toma las 2 puntas de los 2 perfiles, el inglete deberia aplicarse
  solo a la esquina mas cerana al click de seleccion (como hacemos con el Plegar". Earlier, on the whole work: "Ojo con la
  sobreingenieria :)".
- L2 (T1). `MiterEnd`, hidden, "Start" or "End" of the path of the piece, only on a miter at one of two corners. The click
  nearest a corner decides. On the frame of the user, 2656.945 mm mitered before and after folding; the corner stays after an
  edit, saving and opening. A clicked joint at a fold refuses the whole selection; without a click the folds are left out.
  Tried by the user before this: the frame of #331 is right, "2656.94 mm", "ok".
