# Error messages where the user is looking

Branch `feat/error-messages`, own PR. Started 2026-12-27 from a report of the user while trying bent profiles.
Order: Specs, Tasks, Log.

## Specs
- S1 The Create Profile panel shows why a profile of the operation fails, fixed in the panel until it is corrected: "1.
  Mostrarlo en el panel de Create Profile, apenas falla la vista previa, para que lo corrijas sin salir." The other
  errors of bent pieces, "como un recorrido que se cruza, también se verían ahí".
- S2 The error of a section that reaches the axis of a bend gives the measures and the way out: "Edge4: el radio es 100 mm
  y el perfil llega a 125 mm hacia el centro. Agrandá el radio o corré el perfil hacia afuera".
- S3 With no panel open, a profile that stops being valid (its sketch was edited) is told by a notification of FreeCAD,
  "uno solo aunque fallen varias piezas". No toast of our own.
- S4 A pop-up window "solo si hay que decidir algo o se pueden perder datos". The console always gets the detail.
- S5 One small module makes the text (which piece, what happened, how to correct it) and chooses where it is shown. The
  tools move to it one by one, not all at once.

## Tasks
- E1 [S1, S2, S3, S5] the module, the Create Profile panel, the measures, the notification. route=worker; commit=see git log "E1"
- E2 [S4, S5] pop-ups that only inform follow the same rule, tool by tool. route=tbd; commit=

## Log
- L1 (user, 2026-12-27): "El mensaje de error sale solo en la consola? o los mostramos en otro lado tambien?" and "Si
  hagamoslo, pero tengo unas dudas priomero: - Conviene centralizar el manejo de errores para mantener consistencia ? -
  Podriamos implementar una especie de toast que no molesten? Que opinas, pros y contras? o alguna idea mejor?"
- L2 (user): "si" to the proposal quoted in the specs: panel while one is open, FreeCAD's own notification without a
  panel, pop-up only for decisions, console always; in two steps and a PR of its own.
- L3 (parent): six panels (End Miter, Extend / Cut, Drill Hole, Cutout, Folded Bar, Pattern) already share
  create_end_miter_tool._failures; Create Profile has nothing.
- L4 (E1, gentle-ai-worker; probe on 1.1.4 and the weekly): a failed recompute of a document already makes FreeCAD notify,
  one box with a row per piece in error, and write it to the Report view, also with notifications off. So S3 needs no
  notification of ours: it would repeat the row. What differs: FreeCAD tells again a piece that is recomputed and still
  in error, and gives each piece its row instead of a summary.
- L5 (parent): the error goes under Placement, next to the offsets that correct it, and in the orange of Pattern; the
  worker had put it at the end of the panel, out of sight when the panel scrolls. GREEN 142 panel and curved tests.
- L6 Follow-up, also on main: test_task_panel_usability.test_container_switch... fails with a null shape when all
  test_create_profile* and test_task_panel* modules run in one FreeCAD; alone it passes, and the CI order does not show it.
