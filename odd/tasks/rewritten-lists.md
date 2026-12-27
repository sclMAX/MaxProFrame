# Rewritten lists: a BOM or cut list made again in the same sheet keeps nothing of the old one
Making a BOM or a cut list again in its sheet with fewer pieces leaves the old rows, legend and statistics below the
new ones, as if they were valid. Branch fix/rewritten-lists (worktree ../MaxProFrame-lists), its own PR.

## Specs
- S1 (L1): "Al regenerar se borra la lista anterior completa".
- S2 (L1): "y se conserva lo que hayas agregado vos en otras columnas o filas": the texts, formulas, formats and aliases
  of the user stay, also the format the user gave to cells of the list.
- S3 (L4): "Crear una hoja nueva y avisar (recomendado)": "La hoja vieja queda intacta con todo lo tuyo. En el caso normal,
  con notas al costado o sin notas, se reemplaza en la misma hoja. Nunca se pierde nada." It applies when the user wrote
  where the new list goes, inserted rows or columns inside the list, or the sheet is from an earlier version. S3 rules over S2
  where they differ.

## Tasks
- R1 [S1, S2] BOM and cut list (and the piece table if it has the same fault): the sheet remembers what the add-on wrote,
  and only that is replaced. route=worker; commit=d02d11c (CI green; replaced by R2)
- R2 [S1, S3] simpler design: replace in place only when it is safe, else a new sheet. route=worker; commit=89415ba + e01ef68 [x] (review
  approved, CI green, merged in PR #240)

## Log
- L1 (2026-12-26, user choice): "Sí, en un PR aparte (recomendado)": "Al regenerar se borra la lista anterior completa y
  se conserva lo que hayas agregado vos en otras columnas o filas."
- L2 (evidence): from 12 pieces to 1, old pieces 2 to 12 stay below the new one, partly under the new legend, with the
  old legend and statistics. Sheet.clear also removes the format and alias of a cell.
- L3 (R1 evidence, worker): create_bom.write_list writes the three lists; the hidden property WrittenList holds what was
  written. An unchanged cell is replaced or emptied keeping its format and alias (the content "'" does it; "" and clear
  do not). A user's cell in the way moves: down or right with inserted rows or columns, or past the last column with a
  warning. Rows and columns the user inserted are followed. A sheet without record is recognised by titles, legend and
  numbers, in every language shipped; doubtful cells stay. The Piece Table erased every user cell: same fix. RED 27
  failures and 1 error; GREEN 28 new tests, 32 modules in four runs (522 OK). New sheets are identical cell by cell.
  Limits: a value typed over an old list without record is replaced; in 86 of 4900 simulated old sheets some old Parts
  rows stay; a formula by address to a moved cell reads the list.
- L4 (2026-12-26, user choice after the verification): "Crear una hoja nueva y avisar (recomendado)".
- L5 (gentle-ai-verify on d02d11c): S1 and S2 unmet, seven blocking faults, all from accommodating the user's cells in place:
  sheets without record lose user columns and rows that look like the list's; merged cells redirect a write; a copy of the
  list in the same sheet is erased; formulas of other sheets by alias change; moved cells go diagonally and past the last
  column; one row inserted and one removed hides the shift; undoing an insertion breaks aliases (a FreeCAD 1.1.4 fault).
  1000 rows and sheets without structural changes were right.
- L6 (R2 evidence, worker): write_list replaces in place only a list that is as it was written, with nothing of the user
  or merged or bound where the new one goes; else the sheet is not touched, the list goes to a new one and the Report view
  names both and the cell. No cell is moved and no row inserted: create_bom.py -254 +67 lines against d02d11c. The piece
  table view follows its sheet. RED 36 failures and 2 errors of 54 on d02d11c; GREEN 54, other modules 100, 139, 243 and
  82 OK, host 311 OK. 48 new sheets and 3 piece tables equal to origin/main. Limit: merges are read from the saved form
  of the cells; a test covers it.
- L7 (gentle-ai-verify on 89415ba): 10,600 random rewrites over 2,120 sheets lost or changed nothing of the user; S1 met.
  One blocking fault, fixed by the parent (RED 4 failures, GREEN): a text of the user in a cell the new list leaves
  blank stayed there and read as data of another piece; blank cells of the list now count as needed, also in the Piece
  Table. Also fixed: a sheet the user emptied is used again (review advisory R3-001, lineage review-791b4be354b30cb5). On
  the weekly 2026.12.23 the undo of any sheet gives every cell explicit default colors, a FreeCAD fault reproduced
  without the add-on: the undo test compares what the user sees. Follow-ups left: stale rows when an older add-on
  refreshed a Piece Table in between; one sheet given for both lists.
