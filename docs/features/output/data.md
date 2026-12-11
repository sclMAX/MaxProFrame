---
title: Output — data model
owner: sclMAX
sources:
  - freecad/maxproframe/populate_ids.py
  - freecad/maxproframe/populate_ids_tool.py
  - freecad/maxproframe/create_edit_balloons_tool.py
  - freecad/maxproframe/piece_table.py
  - freecad/maxproframe/create_piece_table_tool.py
  - freecad/maxproframe/create_bom.py
  - freecad/maxproframe/create_bom_tool.py
  - freecad/maxproframe/best_fit.py
  - freecad/maxproframe/create_link.py
  - freecad/maxproframe/cut_ends.py
  - freecad/maxproframe/_utils.py
verified: 0e7f30c
status: current
---

# Output — data model

Output owns no database. It writes properties on the pieces (`PID`), adds TechDraw objects (balloons, the piece
table view) and spreadsheets to the `.FCStd` document, and keeps the cut-stock packing in memory only. The property
tables are hand-built from the `addProperty` calls (docs plan, S6).

```mermaid
erDiagram
    PIECE ||--o{ PATTERN_COPY : "LinkedObject, PID follows"
    PIECE ||--o{ DERIVED_PIECE : "trim or cutout copies PID"
    ATTACHED_LINK }o--|| LINKED_PART : "LinkedObject"
    TECHDRAW_VIEW }o--o{ PIECE : "Source"
    TECHDRAW_VIEW }o--o{ ATTACHED_LINK : "Source"
    PAGE ||--o{ TECHDRAW_VIEW : "Views"
    BALLOON }o--|| TECHDRAW_VIEW : "SourceView"
    BALLOON }o--|| PIECE : "TargetName (name only)"
    PIECE_TABLE_VIEW ||--|| PIECE_TABLE_SHEET : "Source"
    PIECE_TABLE_VIEW }o--|{ TECHDRAW_VIEW : "SourceViews (names)"
    BOM_SHEET }o--o{ PIECE : "rows, by value"
    CUTLIST_SHEET }o--o{ PIECE : "rows, by value"
    PIECE {
        string PID "piece ID"
        length Length "tape length"
        string Material
        string SizeName
        float Price
    }
    ATTACHED_LINK {
        string PID
        string MaxProFrameVersion
    }
    BALLOON {
        string TargetName "Name of the piece"
        string Text "copy of PID"
    }
    PIECE_TABLE_VIEW {
        stringlist SourceViews
        string CellStart
        string CellEnd
    }
```

- **PIECE**: a profile, a trim, a cutout or a Folded Bar (see [which objects count](README.md#which-objects-count-as-pieces)).
- **DERIVED_PIECE**: trims and cutouts copy `PID` from their profile on recompute
  (`trimmed_profile.py:TrimmedProfile._update_structure_data`, `extruded_cutout.py:_update_structure_data`:
  `obj.PID = str(prof.PID)`).
- **PATTERN_COPY**: an `App::Link` made by `create_link.add_link` for a Profile Pattern. Its `PID` is set to the
  piece's on each pattern recompute (`profile_pattern.py`, `link.PID = pid`) and by `populate_ids.sync_copies`.
- **BALLOON** keeps only the `Name` of its piece, found again in the view's document
  (`create_edit_balloons_tool.py:view_sources`: "Not XSource"). It is not a FreeCAD link: deleting the piece leaves
  the balloon in place.
- **BOM_SHEET / CUTLIST_SHEET** hold copies of the values at the time they were written. Nothing links them back to
  the pieces, so they go stale when the model changes (see [states](states.md#bom-and-cut-list-sheets)).
- **Stock bars** (`best_fit.py:Stock`, `CutPart`) exist only while the BOM panel runs.

## Data dictionary

### Properties added by this feature

| Entity.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| piece.PID | PropertyString (profile: group "Profile", editable; trim, cutout, Folded Bar: read-only) | Piece ID. Created by the piece's own feature; see [profiles data](../profiles/data.md) | `""` or an [ID text](#id-text) | — | `populate_ids.set_profile_pid`, `set_piece_pid` (count); `ResetIDsCommand.Activated` (`""`); user (profile only) |
| link.PID | PropertyString, group "MaxProFrame", "Profile ID" | ID of an Attached Link | as above | — | `create_link.add_link` (`""`); `PopulateIDsTaskPanel.accept` adds it to a selected link that lacks it; `populate_ids` |
| link.MaxProFrameVersion | PropertyString, group "MaxProFrame" | Workbench version that created the link | `version.py:__version__` | — | `add_link`; `PopulateIDsTaskPanel.accept` (compat) |
| link (extension) | `Part::AttachExtensionPython`, `MapMode = "Deactivated"` | Lets the link be attached; the attachment editor opens after creation | — | — | `add_link`, `LinkCommand.Activated` |
| balloon.TargetName | PropertyString, group "MaxProFrame", "Target Profile" | `Name` of the piece the balloon marks; also how a MaxProFrame balloon is recognised (`is_maxproframe_balloon`) | an object name | — | `create_balloon` |
| balloon.SourceView, Text, OriginX/Y, X/Y | TechDraw properties | View; ID text (`piece_id`); arrow tip at the piece's centre of gravity projected on the view; bubble at `BUBBLE_OFFSET_MM = 20` paper mm from the tip (divided by the view scale) | — | view units (mm, unscaled) | `create_balloon`, `place_balloon` (bubble only on creation) |
| table.SourceViews | PropertyStringList, group "MaxProFrame" | Names of the views whose pieces the table lists; the key to find the table again (sorted, any order) | view names | — | `add_table` |
| table.Source, CellStart, CellEnd | TechDraw properties | The sheet; `A1`; last written cell (`F<rows+1>`) | — | — | `create_piece_table` |

Object names: balloons `Balloon_<piece Label>`, piece table `PieceTable` and `PieceTableView`, links
`<root Label>_Link`, BOM sheet = BOM Name field, else `<Label>_BOM` for one selected object, else `BOM`; cut list
`<BOM name>_CutList` (`create_bom_tool.py:CreateBOMTaskPanel.accept`). FreeCAD makes names unique, so a second run
without selecting the sheets adds new sheets.

### ID text

An ID is `<prefix><value>[ x<count>]` (`populate_ids.py`):

- `value`: a number `1, 2, …` (`int_to_number_str`, ≥ 1) or letters `A … Z, AA, …` (`int_to_letters`, base 26
  without zero). Profiles and links use numbers or letters per `NUMBERING_MODES`.
- `prefix`: free text from the panel, trimmed. Refused when it ends in a character of its own numbering
  (`ambiguous_prefix`) or, with numbers, in `" x"` (`count_like_prefix`).
- `count`: ` x<n>` (`COUNT_SUFFIX = r" x[1-9][0-9]*\Z"`), the number of document pieces with that ID; written only
  with *Group IDs* and *Include Count* (`update_counts`). Reserved-ID scans strip it first (`IdGenerator.__init__`).
- Piece Table order: numbers by value, letters by length then text (`piece_table.py:id_order`).

### BOM sheet (`create_bom.py:make_bom`)

Section "Profiles" (row 1), headers on row 2, data from row 3. One row per piece, or per group when *Group
Profiles / Links* is on.

`'` = written with a leading quote, kept as text. The other cells are set as plain strings and parsed by the
sheet, so a numeric ID or length becomes a number.

| Col | Header | Value as written | `'` |
|---|---|---|---|
| A | Parent | Label of the enclosing fusion, group or Part; with *Full Parent Path* the chain joined by ` / ` | no |
| B | ID | `PID`; grouped: the distinct IDs joined by `, ` | no |
| C | Family | custom profile label, else `CatalogFamily`, else `Family` | no |
| D | SizeName | `SizeName` | no |
| E | Length | `f"{Length.Value:.1f}"` (Folded Bar: `DevelopedLength`), point as separator | no |
| F, G | CutAngle1, CutAngle2 | `cut_ends` text, `localized` | yes |
| H | Ends | `\_/`, `/_/`, `\|_/` or empty | yes |
| I | Drill/Cutout | translated `Yes` when `Cutout` (always for a Folded Bar), else empty | yes |
| J | Quantity | `1`, or the group size | no |
| K | Material | `Material` | no |
| L | ApproxWeight | `str(ApproxWeight)` | no |
| M | Price/U | `str(Price)` of the piece (first piece of a group) | no |
| N | Name | `Label`; grouped: labels joined by `, `; a pattern copy shows its own label | no |

Grouping key (`group_profiles`): parent, family, `round(length, 1)`, material, size, both angles, ends, cutout. The ID
is not in the key, so pieces with different IDs can share a row.

Section "Parts", only with *Include Links*: one blank row, the title, then headers Parent, ID, Part/Type
(`LinkedObject.Label`, or the object's own label for a `Part::`/`PartDesign::` object), Price/U
(`LinkedObject.Price`, else `N/A`), Quantity, Name. Grouped by (parent, part, price) (`group_links`). The sheet ends
with the Legend two rows later (`write_legend`).

### Cut List sheet (`create_bom.py:make_cut_list`)

Built from the **ungrouped** rows, bucketed by key `f"{material}_{family}_{size}"` (`create_bom_tool.py`). Headers
on row 1:

| Col | Header | Value as written |
|---|---|---|
| A | Material | Only on the block title row: `<key> / used = <u>, left = <l>`, plus ` ×<n> bars` when several bars share the plan; `u`, `l` via `decimal_text` |
| B | Stock | 0-based indexes of the bars with this plan, joined by `, ` |
| C | CutPart ID | `PID` |
| D | Length | the BOM length string |
| E, F | CutAngle1, CutAngle2 | larger angle first (`larger_angle_first`); an angle without number goes last; `localized`, text |
| G | Ends | as in the BOM |
| H | Quantity | pieces of that bar with the same ID, length, angles and ends (`group_stock_parts`); a piece without ID is never grouped |

Then "Stock statistics": per key, Length Used (sum of `used`), Stock Used (sum of bar lengths), Stock Count, written
as `f"{…}"` of the floats with no rounding; then the Legend.

Packing (`best_fit.py`): each piece is a `CutPart` of `cut_size = length + kerf`. Pieces are sorted by `cut_size`,
largest first, and each goes into the open bar with the least room left that still fits it, else a new
`Stock(stock_length)`. `used` = sum of `cut_size`; `left = length − used`. A piece with `cut_size` above the stock
length raises `ValueError("Can't fit …")` (`Stock.add_part`).

### Piece Table sheet (`piece_table.py`)

Headers `HEADER` in columns `A–F`: ID, Piece, Quantity, Length, CutAngle1, CutAngle2. One row per ID, in `id_order`.
Every non-empty cell is written as quoted text (`"'" + text`) so `01` or `1442,0` stay as typed (`write_table`).

- Piece: `SizeName`, else `Label`; a link gives the name of what it links (`piece_name`).
- Quantity: pieces of the views with that ID; a piece in several views counts once (`pieces_of` deduplicates by
  `Name`).
- Length, angles: from the first piece of the ID, only for a profile, trim or cutout (`is_cut_piece`): `decimal_text(Length)`
  and `localized(cut_ends(...))`. Anything else gets only its name.

### Number formatting

- `create_bom.py:decimal_text`: one decimal, the decimal point of the default `QtCore.QLocale()`, no group separator
  (`1442.0` / `1442,0`). Used for Piece Table lengths and Cut List titles.
- `create_bom.py:localized`: replaces a `.` between two digits with `QLocale().decimalPoint()`. Used for every angle
  text.
- All other numbers (BOM Length, Quantity, ApproxWeight, Price/U, Cut List Length, statistics) are Python strings
  with a point, left to the spreadsheet to parse and display.
- Translated texts (headers, `Yes`, legend, titles) use `translate("MaxProFrame", …)`; marks and IDs do not.

### Length and cut angles

- **Length** is the piece's `Length` property, the tape length computed by `_utils.py:length_along_normal`; its rules
  are in [profiles data](../profiles/data.md) and the tutorial ("About Length"). A Folded Bar uses `DevelopedLength`.
- **Cut angle text** comes from `cut_ends.py:_angle_text`: `<angle:.1f> <<face size>>` per tilted face, joined by
  ` + `; `0.0` for a square end; one angle without face on Round Bar and Pipe. When an end is not one flat cut it
  falls back to `CuttingAngleA/B` ([cuts data](../cuts/data.md#cut-angles)). The marks are explained by the sheet
  Legend (`create_bom.py:LEGEND`) and the tutorial ("About Angles").

## Money rules

- `Price/U` in the BOM is the piece's `Price` property, written with `str()`: no rounding, no currency, no total.
  For profiles it is `UnitPrice × L / 1000` (`profile.py:Profile.execute`); trims and cutouts copy the profile's
  value ([cuts data](../cuts/data.md#money-rules)); a Folded Bar uses `UnitPrice × length / 1000` for its piece length
  (`folded_bar.py:_copy_profile`).
- A link's price is a `Price` property the user adds to the linked object (tutorial, "Add Other elements"), else
  `N/A`.
- Grouped rows show the price of their first piece; the sheet never multiplies by Quantity.
- Currency: TBD (owner: sclMAX). Precision and rounding for display: TBD (owner: sclMAX); today the spreadsheet's
  default number display applies.

## Retention

Not applicable: everything lives in the user's `.FCStd` document.

## Open questions

- Currency, precision and rounding of `Price/U` (and whether the BOM should show totals). TBD (owner: sclMAX)
- Should BOM grouping include the ID, so pieces numbered apart stay apart? TBD (owner: sclMAX)

See also: [README](README.md) · [States](states.md) · [Flows](flows.md) · [Glossary](../../glossary.md)
