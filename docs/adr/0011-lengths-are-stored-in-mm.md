---
title: 0011 — Lengths are stored in mm and converted only to show them
owner: sclMAX
sources:
  - freecad/maxproframe/expression_fields.py
  - freecad/maxproframe/create_bom.py
  - freecad/maxproframe/piece_table.py
  - freecad/maxproframe/library_manager_dialog.py
  - odd/tasks/user-units.md
verified: cf3546cf
status: current
---

# 0011. Lengths are stored in mm and converted only to show them

- **Status:** accepted (confirmed by sclMAX, 2026-12-30)
- **Date:** 2026-12-29 (commit `084bb87f`; released in 1.20.0)
- **Deciders:** the user, in `odd/tasks/user-units.md` L1 to L3; messages in mm, the development session (L9)
- **Affects:** [output](../features/output/README.md), [libraries](../features/libraries/README.md), every panel with a
  length field, [scripting](../scripting.md)

## Context

The user asked "que maxproframe se maneje en la unidad que seteo el usuario en freecad" (L1). Lengths live in the document,
the library JSON, the saved preferences, the lists and the scripting API. On FreeCAD 1.1.4 the native length field takes
as its value the text it shows: 1.5875 mm in inches becomes 1.524 (L4).

## Decision

We will store and calculate every length in mm, and convert it only where the user reads or types it.

- **In mm always:** library JSON, scripting API and saved preferences (S6: "Ninguno, deben seguir en mm"). Also errors
  and warnings of the pieces, which name the unit (L9).
- **In the unit of the user:** the length fields and summaries of the panels, the library table, and the BOM, Cut List and
  Piece Table, with the unit in the titles. The lists calculate in mm and convert when they write the cell (S3).
- **An untouched value does not change:** "abrir y aceptar un panel en pulgadas no debe modificar una medida que no
  tocaste" (S2). A field keeps the exact mm apart from the text it shows (`expression_fields.py:_LengthKeeper`).
- **Scripts get mm** unless they ask for `user_units=True` in `make_bom_from_objects`.

## Alternatives considered

| Option | Why not |
|---|---|
| JSON, API and preferences in the unit of the user | The user chose mm for all three (S6). The reason was not recorded |
| FreeCAD's native length field alone | It rounds the value on 1.1.4, and in the metric schemas shows 12345 mm as 12,35 m (L4, L5) |
| Errors and warnings in the unit of the user | Scripts and the Report view share them, and converting numbers inside a text could show a wrong range (L9) |

## Consequences

- **Good:** libraries and scripts give the same result with any unit setting.
- **Good:** with the settings that show mm, fields and lists stayed as they were (L8, L11).
- **Bad:** a user in inches still reads errors in mm.
- **Bad:** every new length field and list has to go through the shared helpers; a plain field shows mm.
