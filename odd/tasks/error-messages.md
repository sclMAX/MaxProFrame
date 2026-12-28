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
- S6 "Si OK de Create Profile falla y el panel queda abierto, tiene que seguir reaccionando: vista previa, selección,
  avisos y la edición por arista, como antes de apretar OK."

## Tasks
- E1 [S1, S2, S3, S5] the module, the Create Profile panel, the measures, the notification. route=worker; commit=see git log "E1"
- E2 [S4, S5] pop-ups that only inform follow the same rule, tool by tool. Branch feat/error-popups, own PR.
  - E2a [S4, S5] the shared helper in error_messages.py and the three pop-ups of Create Profile. route=worker; commit=see git log "E2a"
  - E2b [S4, S5] the library manager and the profile editor, after E2a. route=worker; commit=see git log "E2b"
  - E2c translations and CHANGELOG, once, after rebasing on the merge of PR #241. route=parent; commit=see git log "E2c"
- E3 [S6] Create Profile keeps working after an OK that failed. Branch fix/create-profile-after-failed-ok, own PR.
  route=inline; commit=see git log "E3"
- E4 [S1] the texts are in sight on a real window. Branch fix/error-text-in-sight, own PR. route=inline; commit=see git log
  "E4"
- E5 [S1] the text gets into sight also when the panel is still being laid out. Branch fix/error-scroll-settled, own PR.
  route=inline; commit=see git log "E5"
- E6 [S1] the messages of the Extend / Cut, Notch and Drill Hole panels get into sight. Branch fix/panel-messages-in-sight,
  own PR. route=inline; commit=see git log "E6"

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
- L7 (user, 2026-12-27): "Quiero que revisces que estan haciendo otros agentes en el proyecto y te comuniques con ellos para
  acelerar lo maximo posible el desarrollo, si es necesario crea mas agentes y dirigelos, entiendes la idea ?" E2 is taken
  by the Orquestador session; Curvas keeps T5b and T6 of curved-profiles.
- L8 (parent, E2 inventory by gentle-ai-explore; readings of S4, not words of the user): the pop-ups that only inform are in
  Create Profile (create_profiles_tool.py:2289, :2344, :2437), the profile editor (custom_profile_editor.py:137) and the
  library manager. The status line of the library manager is its panel. "Select a row" hints only inform. The two warnings
  that an edit session was closed with its changes lost (library_manager_dialog.py:2652, :2664) stay pop-ups. Extend / Cut,
  Notch, Drill Hole and Cutout have none to change.
- L9 (E2a; probe on 1.1.4 and the weekly, same result): out of a recompute PrintUserError and PrintUserWarning notify but
  do not write to the Report view; PrintError and PrintWarning do both; PrintMessage only writes. So tell() uses
  PrintMessage and a label in a panel, and PrintError alone without one. A failed OK has two paths: deferred (first import
  of a section), the panel is closed and FreeCAD notifies; otherwise the panel stays open and shows it. RED 47 tests with
  13 failures and 3 errors, GREEN 114 on both versions.
- L10 (E2b): the 35 pop-ups of L8 are text now, none turned out to need a decision. They go to the status line, or to the
  profile editor or the section review while one covers the manager. The warning before the unsaved changes question
  (:877) went too: Save fails with the same reason and keeps the edits. GREEN 204 tests on both versions.
- L11 For E2c, no new texts. No longer used by the code: "Select Edges or set Length to create a profile\n", "Not Accepting
  CreateProfile\nSelect Edges or set Length\n", "Failed to load libraries: %s", "Could not calculate weight: %s",
  "Security Warning", "Error". "Create Profile" and "Information" look unused but tests or a plain string still need them.
- L12 Follow-up, also on main: after a failed OK that keeps the panel open, Create Profile no longer reacts to changes
  (clean() already stopped it), so its reason stays until the next OK or Cancel.
- L13 (Orquestador session, approved by the user, 2026-12-27): S6, and "OK falla, se corrige el dato, la vista previa y el
  aviso se actualizan, y un segundo OK crea el perfil una sola vez. Que Cancelar después de un OK fallido no deje objetos ni
  observadores, y que el OK normal siga igual." E2 is merged (PR #245).
- L14 (E3) clean() stays before the creation, so an OK that works does what it did; when a direct OK fails, _resume() opens
  the transaction again and observes again. The previews are not made at once, they would fail the same way: the first
  change makes them, and the reason stays until then. A preview that still fails puts its own reason. The deferred OK has
  no panel to resume. A ReferenceError used to skip the rollback and the reason; now it is a failure like any other.
- L15 (E3) RED 19 tests with 5 failures and 5 errors. GREEN on the 27 modules that use the panel: 276 tests on the weekly;
  on stable 275, and the one left was a race of the test helper notified(), also on main: a slow OK leaves the Report view
  text posted behind its timer. Reproduced with a delay, fixed in the helper.
- L16 (E2c) The six texts of L11 are out of both catalogs, nothing on main used them; no new texts. The CHANGELOG has a line
  for E2 and one for E3. E3 is merged (PR #247). The catalogs keep many older unused texts, out of this scope.
- L17 (E4, asked by the Orquestador session: look at the messages in a real window). FreeCAD 1.1.4 and the weekly in a
  virtual KWin, dark in Spanish and light in English, screenshots looked at. Two defects the offscreen tests did not see:
  the text of Create Profile was below the part of the panel in sight (819 px in a panel that shows 274), so OK seemed to do
  nothing; in the section review the text squeezed the fields and cut the code. Fixed in tell(): it scrolls the panel or
  makes the dialog taller. RED 2 failures, GREEN 128 tests on stable, 31 of the changed modules on the weekly. The
  orange of the errors, fixed at #c06000, had a contrast of 1.5 on the dark theme of the weekly and 2.6 on the one of 1.1.4:
  color_errors() gives a light or a dark one by the theme, also in Profile Pattern; 4.7 to 9.4 measured on the
  screenshots, RED 4 themes. Right as
  they were: the notification, the status line (also with a text of two lines) and the profile editor. Left as it is: the
  status line has no color of its own for errors, by its earlier design.
- L18 (E5, reported by the Orquestador session: test_it_is_scrolled_into_sight failed once on Windows, run 52139808873, the
  text ending at pixel 300 of 250). Not only the test: the scroll of E4 was done once, and FreeCAD lays the panel out in
  several steps. With OK pressed as the panel opens the text stayed out of sight for good, on 1.1.4 and the weekly too.
  Now each change of the height of the panel scrolls again, without waits, until the user scrolls or the text is hidden.
  The test no longer guesses when the panel is ready. RED 2 failures on stable and 3 on the weekly of 3 tests; GREEN 23
  tests three times on both, and 80 of the other modules that tell a text.
- L19 (E5) The first run with Windows (52142604631) passed these tests there and had a SIGSEGV on stable, in the event filter
  of help_viewer.py while a language change was delivered, after these tests in the same process. Not reproduced: 6 runs of
  the same order and 4 of a stress test. The object that scrolls no longer deletes itself inside its own signal, the one
  suspicious thing in the change; the cause is not proven. test_nothing_to_make... failed when it ran first in a FreeCAD,
  also on main: it now measures the document once the panel has settled.
- L20 (E6, looking at the new panels in the virtual KWin, dark and light, stable 1.1.4 and weekly 2026-12-23) On a 1600x1000
  window the warning and the error of Drill Hole and the error of Extend / Cut were below the visible part of the panel, with
  nothing to tell there was one. They scroll into sight as those of Create Profile do; while a number is typed its field
  stays in sight first. The cutout panel fits and needed nothing. RED and GREEN on stable, 26.3 and weekly.
- L21 (E6, gentle-ai-verify on 2384d46) Blocking, fixed with its test: Drill Hole did not scroll to a warning it opened with,
  because only the error was looked at when the panel is shown. Left, not blocking: on stable a retry of Extend / Cut
  renames the preview, so the same error counts as new and scrolls again; OK pressed again with the same error does not
  scroll back to it; a hole in error opens its panel without a message, as before; an old
  message comes back into sight when Pattern is checked, until the user scrolls, as in Create Profile.
- L22 (E6) CI of 37dd307, stable 5/6: "QSpinBox already deleted" with the panel open. A defect of the program, not of the
  test: on 1.1.4 PySide makes what window().focusWidget() returns a child of the wrapper of the main window, and the field
  is invalid once Python frees that wrapper. QApplication.focusWidget() does not. The test looks at the owner of the field.
