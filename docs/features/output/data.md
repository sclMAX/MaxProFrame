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
  - freecad/maxproframe/user_units.py
  - freecad/maxproframe/folded_bent.py
verified: 5027b899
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
    BOM_SHEET {
        map WrittenList "address to content"
    }
    CUTLIST_SHEET {
        map WrittenList "address to content"
    }
    PIECE_TABLE_SHEET {
        map WrittenList "address to content"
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
- **Stock bars** (`best_fit.py:Stock`, `CutPart`) exist only while `create_bom.py:make_bom_from_objects` runs.

## Data dictionary

### Properties added by this feature

| Entity.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| piece.PID | PropertyString (profile: group "Profile", editable; trim, cutout, Folded Bar: read-only) | Piece ID. Created by the piece's own feature; see [profiles data](../profiles/data.md) | `""` or an [ID text](#id-text) | — | `populate_ids.set_profile_pid`, `set_piece_pid` (count); `populate_ids.reset_ids` (`""`); user (profile only) |
| link.PID | PropertyString, group "MaxProFrame", "Profile ID" | ID of an Attached Link | as above | — | `create_link.add_link` (`""`); `populate_ids.add_link_properties`, which `PopulateIDsTaskPanel.accept` calls on each selected link, when it lacks it; `populate_ids`; `reset_ids` (`""`) |
| link.MaxProFrameVersion | PropertyString, group "MaxProFrame" | Workbench version that created the link | `version.py:__version__` | — | `add_link`; `populate_ids.add_link_properties` |
| link (extension) | `Part::AttachExtensionPython`, `MapMode = "Deactivated"` | Lets the link be attached; the attachment editor opens after creation, when a single link is made | — | — | `add_link`, `LinkCommand.Activated` |
| balloon.TargetName | PropertyString, group "MaxProFrame", "Target Profile" | `Name` of the piece the balloon marks; also how a MaxProFrame balloon is recognised (`is_maxproframe_balloon`) | an object name | — | `create_balloon` |
| balloon.SourceView, Text, OriginX/Y, X/Y | TechDraw properties | View; ID text (`piece_id`); arrow tip at the piece's centre of gravity projected on the view; bubble at `BUBBLE_OFFSET_MM = 20` paper mm from the tip (divided by the view scale) | — | view units (mm, unscaled) | `create_balloon`, `place_balloon` (bubble only on creation) |
| table.SourceViews | PropertyStringList, group "MaxProFrame" | Names of the views whose pieces the table lists; the key to find the table again (sorted, any order) | view names | — | `add_table` |
| table.Source, CellStart, CellEnd | TechDraw properties | The sheet written last; `A1`; last cell of the table (`F<rows+1>`, or `G<rows+1>` with bends) | — | — | `create_piece_table` |
| sheet.WrittenList (BOM, Cut List, piece table) | PropertyMap, group "MaxProFrame", hidden | The [list as MaxProFrame wrote it](#how-a-list-is-written) | `{address: content}`, the content as `getContents` gives it back | — | `create_bom.write_list` |

Object names: balloons `Balloon_<piece Label>`, piece table `PieceTable` and `PieceTableView`, links
`<root Label>_Link`, BOM sheet = BOM Name field, else `<Label>_BOM` for one selected object, else `BOM`; cut list
`<BOM name>_CutList` (`create_bom.py:make_bom_from_objects`). FreeCAD makes names unique, so a second run
without selecting the sheets adds new sheets.

### ID text

An ID is `<prefix><value>[ x<count>]` (`populate_ids.py`):

- `value`: a number `1, 2, …` (`int_to_number_str`, ≥ 1) or letters `A … Z, AA, …` (`int_to_letters`, base 26
  without zero). Profiles and links use numbers or letters per `NUMBERING_MODES`.
- `prefix`: free text from the panel, trimmed. Refused when it ends in a character of its own numbering
  (`ambiguous_prefix`) or, with numbers, in `" x"` (`count_like_prefix`). The panel says so; `populate_ids` itself
  raises `ValueError` before it writes anything (`check_prefix`).
- first value of the "start at" scheme: a whole number from 1, or letters A to Z in either case; anything else raises
  `ValueError` before anything is written (`check_start`). Only the value of a kind that gets IDs is read.
- `count`: ` x<n>` (`COUNT_SUFFIX = r" x[1-9][0-9]*\Z"`), the number of document pieces with that ID; written only
  with *Group IDs* and *Include Count* (`update_counts`). Reserved-ID scans strip it first (`IdGenerator.__init__`).
- Piece Table order: numbers by value, letters by length then text (`piece_table.py:id_order`).

### Identical pieces

What *Group IDs* takes as one piece (`populate_ids.py:group_identical_profiles`). Family (or custom profile label),
material and size must be the same, and:

- **Straight piece**: each solid has the same face count, and volume, area and principal moments within
  `SHAPE_TOLERANCE = 1e-6`, relative (`shape_measures`, `same_measures`). A piece and its mirror image have the same
  measures, so the left-hand and the right-hand one share an ID.
- **Piece without a solid**: the same length, `CuttingAngleA/B` and cutout flag.
- **Bent piece** ([profiles](../profiles/README.md)): the two are bent alike read from end A or turned end for end
  (`same_bends`, `bend_matches`). Straights, radii, developed lengths (with the K-factor), angles, the turn between the
  planes of
  consecutive bends, the cuts of the ends and the section as it sits in the bends must each agree within
  `BEND_TOLERANCE = 0.05` (mm or degrees). A mirror image is another piece, unless it is the same piece turned over, as
  a tube bent in one plane.
- **Bent piece with cutouts or drill holes**: also what these take off, solid by solid, on the axes of its bends: volume
  within `CUT_VOLUME_TOLERANCE = 1e-3` (relative), place within `CUT_DISTANCE = 0.05` mm, and how it sits
  (`cut_moments`, `same_cuts`).
- **Folded Bar**: each face of one is on a face of the other once moved and turned, within the same
  tolerances as those cuts, and the developed lengths agree within `BEND_TOLERANCE` (`BarShape`, `same_bends`). Its mirror
  image is another piece, unless it is the same bar turned over. The BOM and the cut list give each its own row too.
  A bar whose arc is drawn as several edges is another piece than one with the same arc in one edge.

A piece in error, and a bent piece whose cuts cannot be measured to compare it with another, are each a group of their
own, named in the Report view (`warn_if_in_error`, `warn_not_measured`). A Notch of a bent profile is still compared as
a straight piece (`bent_profile`).

The BOM and the Cut List use `same_bends` too (`create_bom.py:bend_keys`), but not `same_cuts`: two bent pieces that
differ only in their holes can share a BOM row and have two IDs.

### How a list is written

BOM, Cut List and Piece Table all go through `create_bom.py:write_list`, which takes every cell of the new list, the
blank ones too.

- The sheet keeps the cells written in its hidden `WrittenList`. Blank cells are not in it.
- The old list is replaced only when `why_not_replaced` finds nothing of the user at risk (reasons in
  [states](states.md#bom-and-cut-list-sheets)). Old cells the new list does not fill are set to a lone quote, which
  empties them and keeps their format and alias. Every other cell of the sheet stays.
- Else the sheet is left as it is and the list goes to a new sheet, with a warning in the Report view.
- The sheet written is returned, by `make_bom` and `make_cut_list` too, and may not be the one passed.
  `make_bom_from_objects` returns both: (BOM, cut list or `None`).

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
| O | Bends | Only when a listed piece is bent: `bends_text`, the [bends](#bends-column) of the piece, `localized` | yes |

From the panel (`user_units=True`), with a unit schema of FreeCAD that does not show mm (`SCHEMA_UNITS`), lengths, bend
radii and weights are written in the `ListUnits` of the user and the titles name the unit: `Length (in)`,
`ApproxWeight (lb)`. Feet and fractions are written in decimal inches, so a column adds up. The length is that of the
piece (`exact_length`), not the one rounded to 0.1 mm to group. The same goes for the cut list, and for the
piece table always: it has no `user_units` argument (`piece_table.py:piece_texts`, `table_rows`, `write_table`).

Grouping key (`group_profiles`): parent, family, `round(length, 1)`, material, size, both angles, ends, cutout and
bends. Pieces bent alike take the length, angles and ends of the first of them (`bend_keys`); a piece in
error shares its row with no other. The ID is not in the key, so pieces with different IDs can share a row.

Section "Parts", only with *Include Links*: one blank row, the title, then headers Parent, ID, Part/Type
(`LinkedObject.Label`, or the object's own label for a `Part::`/`PartDesign::` object), Price/U
(`LinkedObject.Price`, else `N/A`), Quantity, Name. Grouped by (parent, part, price) (`group_links`); a
link that lost what it shows keeps its own row, with no Part/Type and price `N/A`. The sheet ends
with the Legend two rows later (`write_legend`), which explains `R` only when a piece is bent (`BENDS_LEGEND`).

### Cut List sheet (`create_bom.py:make_cut_list`)

Built from the **ungrouped** rows, bucketed by key `f"{material}_{family}_{size}"` (`make_bom_from_objects`). Headers
on row 1:

| Col | Header | Value as written |
|---|---|---|
| A | Material | Only on the block title row: `<key> / used = <u>, left = <l>`, plus ` ×<n> bars` when several bars share the plan; `u`, `l` via `decimal_text` |
| B | Stock | 0-based indexes of the bars with this plan, joined by `, ` |
| C | CutPart ID | `PID` |
| D | Length | the BOM length string |
| E, F | CutAngle1, CutAngle2 | larger angle first (`larger_angle_first`); an angle without number goes last; `localized`, text |
| G | Ends | as in the BOM |
| H | Quantity | pieces of that bar with the same ID, length, angles, ends and bends (`group_stock_parts`); a piece without ID is never grouped |
| I | Bends | As in the BOM, only when a listed piece is bent |

Then "Stock statistics": per key, Length Used (sum of `used`), Stock Used (sum of bar lengths), Stock Count, written
as `f"{…}"` of the floats with no rounding, or with `length_number` in the unit of the user; then the Legend.

Packing (`best_fit.py`), in mm: each piece is a `CutPart` of `cut_size = length + kerf`, its length rounded to 0.1 mm, or
`exact_length` when the lists show another unit. Pieces are sorted by `cut_size`,
largest first, and each goes into the open bar with the least room left that still fits it, else a new
`Stock(stock_length)`. `used` = sum of `cut_size`; `left = length − used`. A piece with `cut_size` above the stock
length raises `PieceTooLong`, a `ValueError` ("Can't fit …"), before any sheet is written (`Stock.add_part`).

### Piece Table sheet (`piece_table.py`)

Headers `HEADER` in columns `A–F`: ID, Piece, Quantity, Length, CutAngle1, CutAngle2; and `G`, Bends, only when a
listed piece is bent. One row per ID, in `id_order`.
Every non-empty cell below the header is written as quoted text (`"'" + text`) so `01` or `1442,0` stay as typed (`write_table`).

- Piece: `SizeName`, else `Label`; a link gives the name of what it links (`piece_name`).
- Quantity: pieces of the views with that ID; a piece in several views counts once (`pieces_of` deduplicates by
  `Name`).
- Length, angles, bends: from the first piece of the ID, only for a profile, trim or cutout, or a link to one
  (`is_cut_piece`): `decimal_text(Length)`, `localized(cut_ends(...))` and `localized(bends_text(...))`. Anything else,
  a Folded Bar too, gets only its name; a Folded Bar with bent pieces, also its bends.

### Bends column

`create_bom.py:bends_text`: `R<radius> <angle>°` per bend, joined by ` / `, from end A to end B
(`R100.0 90.0° / R150.0 45.0°`). The radius is on the neutral axis, in mm or in the unit of the user. An arc drawn as several edges is one bend
(`populate_ids.py:_merged_bends`). A straight piece leaves it blank, and a list without bent pieces has no such column.
A Folded Bar shows the bends of its bent pieces from the start of the bar, not its folds.
The straights between the bends and their planes are not shown, so two rows can read the same and be different pieces.

### Number formatting

- `create_bom.py:decimal_text`: one decimal, the decimal point of the default `QtCore.QLocale()`, no group separator
  (`1442.0` / `1442,0`); in the unit of the user, the decimals of its `ListUnits`. Used for Piece Table lengths and Cut List titles.
- `create_bom.py:localized`: replaces a `.` between two digits with `QLocale().decimalPoint()`. Used for every angle
  and bends text.
- All other numbers (BOM Length, Quantity, ApproxWeight, Price/U, Cut List Length, statistics) are Python strings
  with a point, left to the spreadsheet to parse and display.
- Translated texts (headers, `Yes`, legend, titles) use `translate("MaxProFrame", …)`; marks and IDs do not.

### Length and cut angles

- **Length** is the piece's `Length` property, the tape length computed by `_utils.py:length_along_normal`; its rules
  are in [profiles data](../profiles/data.md) and the tutorial ("About Length"). The lists read that
  property and measure no length themselves:
  - A round tube or bar, and a custom section with no straight side outside, is the tip-to-tip extent (`_is_round`).
  - A bent piece is the straight bar it is cut from: its developed length on the neutral axis, with what its
    [K-factor](../../glossary.md#k-factor-bent-piece) adds, up to the longest side of that bar when its ends are cut at
    an angle.
  - A Folded Bar uses `DevelopedLength`.
- **Cut angle text** comes from `cut_ends.py:_angle_text`: `<angle:.1f> <<face size>>` per tilted face, joined by
  ` + `; `0.0` for a square end; one angle without face on Round Bar and Pipe. The cuts of a bent piece
  are those of the straight bar it is bent from. When an end is not one flat cut, a straight round piece has its ends cut in
  different planes, or a bent piece is in error, it falls back to `CuttingAngleA/B` ([cuts data](../cuts/data.md#cut-angles)). The marks are explained by the sheet
  Legend (`create_bom.py:LEGEND`) and the tutorial ("About Angles").

## Money rules

- `Price/U` in the BOM is the piece's `Price` property, written with `str()`: no rounding, no currency, no total.
  For profiles it is `UnitPrice × L / 1000` (`profile.py:Profile.execute`), `L` the developed length of a
  bent one, with what its K-factor adds; trims and cutouts copy the profile's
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
