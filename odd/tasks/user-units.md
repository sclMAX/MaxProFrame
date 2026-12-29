MaxProFrame shows and takes lengths in the unit schema the user chose in FreeCAD; everything is stored in mm.
Branch: feat/user-units (from origin/main f0278ad1), worktree ../MaxProFrame-units.
Native runner: `../MaxProFrame/.freecad-test/tests-turn.sh stable|26.3|weekly <reports dir> --test <test_module>` (at most two turns at once).

## Specs

- S1. (L1) "hacer que maxproframe se maneje en la unidad que seteo el usuario en freecad": the length fields of the panels show and take the unit schema of the active document.
- S2. (L2) "abrir y aceptar un panel en pulgadas no debe modificar una medida que no tocaste", with a test per panel.
- S3. (L2) BOM, cut list and piece table follow the user's unit: "con la unidad en el encabezado y números en las celdas. Con pies y pulgadas usaría pulgadas decimales". They calculate in mm and format when the cell is written.
- S4. (L2) "¿El peso lineal pasa a lb/ft en los esquemas imperiales?" Yes, with a formatter of our own.
- S5. (L2) Messages, summaries and the library editor follow the unit too.
- S6. (L2) "JSON, API de scripting y preferencias guardadas": "Ninguno, deben seguir en mm".
- S7. (L3) "en un worktree y rama para esta feature".

## Tasks

- T1 (S1) Probe the native field on 1.1.4 and 26.3. Route: inline. Done: L4.
- T2 (S1, S2) Common layer in expression_fields.py and the profile pattern panel. Route: inline. Done: L6.
- T3 (S1, S2) Drill hole, cutout, parametric line, interlock and folded bar panels. Route: inline. Done: L6.
- T4 (S1, S2) Create / edit profile fields (.ui) and the BOM panel fields. Route: inline. Done: L7.
- T5 (S3, S4) BOM, cut list, piece table. Route: inline. Done: L8.
- T6 (S5) Messages and summaries. Route: inline. Done: L9.
- T7 (S5, S6) Library editor. Route: inline. Done: L9.
- T8 (S1, S2) Extend / cut, notch and end miter panels: last, other branches change them. Route: inline. Done: L9.
- T9 (S1-S6) Docs, help, CHANGELOG, Spanish translations. Route: inline. Done: L10.

## Log

- L1. User: "Hola, quiero que analicemos como freecad maneja las unidades (mm, pulgadas, etc.) y vemos como podemos hacer que maxproframe se maneje en la unidad que seteo el usuario en freecad. Nota: hay otro agente trabajando en el repo"
- L2. Proposal quoted in S2-S6, accepted by L3.
- L3. User: "SI, en un worktree y rama para esta feature"
- L4. T1, es_AR locale, 1.1.4 and 26.3 (final). `Gui::QuantitySpinBox` takes units and expressions on both and does not hang (the hang seen while exploring did not come back). On 1.1.4 its value IS the text it shows: 1.5875 mm in inches becomes 1.524, on set and on focus out; 26.3 keeps it. 1.1.4 also ignores a rawValue out of range, 26.3 clamps it. Setting `value` to a Quantity whose Format has a Precision keeps that precision on both. An unknown text (`1 1/2 in`) leaves the last valid value; `1" + 1/2"` works. In a comma locale `12.5` reads 125 on 1.1.4, as the current field does.
- L5. Decision: in the schemas that show mm the field stays today's Gui::DoubleSpinBox (the native one would show 12345 mm as 12,35 m and read a bare number in m). In the others it is the native one with a keeper that holds the exact mm and gives it value() / setValue() / valueChanged in mm.
- L6. T2, T3: `_LengthKeeper` shows first and tells last, as Qt's fields do; its native range is 1000 times wider because 1.1.4 refuses the first m of "12 mm" (12 m) at the maximum. The K factor is a `number_field`. A document takes its own UnitSystem back on activation, so tests set it there (`use_schema`). Checks: 379 tests of the ten modules OK on 1.1.4 and 26.3; the panel modules also ran with the native field forced in mm: what fails there is a test typing the K factor with the decimal point of another field.
- L7. T4: T2 left Create / Edit Profile unable to open in inches (the offsets use setPrefix); fixed here. `show_user_unit` replaces a .ui field in the layout of its parent (from the form's layout it was left as a window of its own). The section fields of create_profiles2.ui are never shown and stay in mm; the Information labels show them in the user's unit. `length_text` writes the user's unit. Checks: 161 tests OK on 1.1.4 and 26.3. `test_container_switch_replaces_previews_live_and_ok_commits_what_is_shown` fails with a NULL shape when run after test_task_panel_edge_properties, test_create_profile_apply, test_task_panel_preview, test_profile_edit_expressions and test_c_profile_ui: main (6156a573) fails the same.
- L8. T5: scripts and agents share `make_bom_from_objects`, so the unit is an option (`user_units`, off) that the panel turns on: S6 holds. In the schemas in mm no cell changes, titles included. Weights follow too (lb in the imperial schemas). The size in `45.0 <80` is a face of the section and stays in mm. Checks: 322 tests of twelve list modules on 1.1.4 and 26.3, the only failures in the expectations of the new test, corrected.
- L9. T6-T8: the summaries of the panels follow the unit (`length_text`); the errors and warnings of the pieces stay in mm, always named: scripts and the Report view share them, and converting the numbers inside a text could show a wrong range ("between 3 and 8 mm"). The library table keeps mm and kg/m in its items and converts only what it shows and what is typed (`_UnitDelegate`), so what reads, checks and saves it did not change. Extend / Cut, Notch and End Miter take one line each.
- L10. T9: docs/tutorial.md gains "## Units". No new translated text: the unit is put in the translated one.
- L11. Closing, on b6bfcfd7 (main 6156a573 merged): full suite OK on 1.1.4 (6 shards) and 26.3 (5 shards; shard 4 reached its 900 s limit with 656 passed and none failed, the modules left ran apart, 300 OK). The same 3564 tests ran on both. Weekly not run. Looked at Drill Hole, Create Profile and the library in inches on 1.1.4. Risk: item 3 (the shared length_field, make_bom and library table), covered by the schemas in mm keeping their fields and lists. Native assess: medium, review not due.
