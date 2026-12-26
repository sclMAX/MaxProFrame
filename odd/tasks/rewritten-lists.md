# Rewritten lists: a BOM or cut list made again in the same sheet keeps nothing of the old one
Making a BOM or a cut list again in its sheet with fewer pieces leaves the old rows, legend and statistics below the
new ones, as if they were valid. Branch fix/rewritten-lists (worktree ../MaxProFrame-lists), its own PR.

## Specs
- S1 (L1): "Al regenerar se borra la lista anterior completa".
- S2 (L1): "y se conserva lo que hayas agregado vos en otras columnas o filas": the texts, formulas, formats and aliases
  of the user stay, also the format the user gave to cells of the list.

## Tasks
- R1 [S1, S2] BOM and cut list (and the piece table if it has the same fault): the sheet remembers what the add-on wrote,
  and only that is replaced. route=worker; commit=

## Log
- L1 (2026-12-26, user choice): "Sí, en un PR aparte (recomendado)": "Al regenerar se borra la lista anterior completa y
  se conserva lo que hayas agregado vos en otras columnas o filas."
- L2 (evidence): from 12 pieces to 1, old pieces 2 to 12 stay below the new one, partly under the new legend, with the
  old legend and statistics. Sheet.clear also removes the format and alias of a cell.
