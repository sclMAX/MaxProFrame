# Rewritten lists: a BOM or cut list made again in the same sheet keeps nothing of the old one
Making a BOM or a cut list again in its sheet with fewer pieces leaves the old rows, legend and statistics below the
new ones, as if they were valid. Branch fix/rewritten-lists (worktree ../MaxProFrame-lists), its own PR.

## Specs
- S1 (L1): "Al regenerar se borra la lista anterior completa".
- S2 (L1): "y se conserva lo que hayas agregado vos en otras columnas o filas": the texts, formulas, formats and aliases
  of the user stay, also the format the user gave to cells of the list.

## Tasks
- R1 [S1, S2] BOM and cut list (and the piece table if it has the same fault): the sheet remembers what the add-on wrote,
  and only that is replaced. route=worker; commit=(R1 commit; review, verify
  and CI pending)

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
