# Panels: two defects left for 1.19.0
Found while looking for the SIGSEGV of run 52337042806 (`ci-native-stability.md`, L23). Left out of 1.18.0 by the Orquestador on 2026-12-28.
Risk: item 4 for T1 (lifetime of Qt objects).

## Specs
- S1. Closing Create Profiles leaves none of its forms in memory.
- S2. Link asked for while its attachment editor is open makes no second link and raises no error. What it does instead is to be decided.

## Tasks
- [ ] T1 [S1] Free the hidden form of Create Profiles when the panel closes.
- [ ] T2 [S2] Link with the editor open.

## Log
L1. The Orquestador, verbatim: "El formulario oculto de Crear perfiles y el segundo Link: a la 1.19.0, anotados en odd/tasks con su medición."
L2. T1, measured on 1.1.4 and 26.3 with Create Profiles opened on one edge and closed 60 times, 30 with `closeDialog` and 30 with Cancel, events and deferred deletes processed and `gc.collect()` after each: one more top-level QDialog and 57 more widgets each time, both ways, in both versions (1.1.4: 851 widgets after the first, 4214 after the last; 26.3: 777 and 4140).
  - Likely `BaseProfileTaskPanel._legacy_form` (`create_profiles2.ui`): it has no parent, FreeCAD is never given it, and nothing deletes it. In another run, after the panel closed, the wrapper of the shown form was invalid and that of the hidden one still valid.
  - The form is loaded the same way in 1.17.4 and 1.17.5; not measured there.
  - Effect seen: a change of language reaches the fields of every form left (2.9 million deliveries to `_MixedPresentation` in 293 rounds). No crash and no error.
L3. T2, on 1.1.4 and 26.3, the same before and after #297: with the editor open, Link makes `Box_Link001`, `Gui.Control.showDialog` raises `RuntimeError: Active task dialog found`, and the transaction is left open (`HasPendingTransaction` True).
