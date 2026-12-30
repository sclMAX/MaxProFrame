---
title: Output — states
owner: sclMAX
sources:
  - freecad/maxproframe/populate_ids.py
  - freecad/maxproframe/populate_ids_tool.py
  - freecad/maxproframe/create_edit_balloons_tool.py
  - freecad/maxproframe/create_piece_table_tool.py
  - freecad/maxproframe/piece_table.py
  - freecad/maxproframe/create_bom.py
  - freecad/maxproframe/create_bom_tool.py
  - freecad/maxproframe/_utils.py
verified: b6263bd7
status: current
---

# Output — states

No Output object has a status field or enum. The lifecycles below are read from what each command writes:
the value of `PID`, whether a balloon or table exists, and whether a sheet is new or overwritten. Every
transition made by a command runs inside one document transaction, so Undo goes back one step. The functions a script
calls open no transaction.

## Piece ID (`PID`)

```mermaid
stateDiagram-v2
    [*] --> NoID: piece created (PID empty)
    NoID --> Numbered: Populate IDs
    Numbered --> Numbered: Populate IDs again, not Keep existing
    Numbered --> Counted: Populate IDs, Group IDs and Include Count
    NoID --> Counted: Populate IDs, Group IDs and Include Count
    Counted --> Counted: count of another run changes
    Numbered --> NoID: Reset IDs (Yes)
    Counted --> NoID: Reset IDs (Yes)
    Numbered --> Numbered: user edits PID (profile, link)
```

`Numbered` is `<prefix><value>`; `Counted` adds ` x<n>` (see [ID text](data.md#id-text)).

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| NoID | Numbered | OK in Populate IDs | piece was selected when the panel opened; prefixes and first value valid (`check_prefix`, `check_start`) | `PopulateIDsTaskPanel.accept` → `populate_ids.populate_ids` → `set_profile_pid` / `l.PID = …` |
| Numbered | Numbered (new value) | OK in Populate IDs | *Keep existing IDs* off (with it on, pieces with an ID are dropped from the selection) | `populate_ids` (`if keep_existing`) |
| any | Counted | OK in Populate IDs | *Group IDs* and *Include Count* both on | `populate_ids` → `update_counts` → `set_piece_pid`, `set_link_pid` |
| Counted (unselected piece) | Counted (new count) | Populate IDs on other pieces | piece carries an ID just assigned, or an ID the selection left and it shows a count | `update_counts` (`base in assigned or base in vacated and pid != base`) |
| Numbered / Counted | NoID | Reset IDs, answer Yes | selection has at least one own `PID` to clear | `ResetIDsCommand.Activated` → `populate_ids.reset_ids` (`ids_to_clear`, `set_profile_pid(o, "")`) |
| any | previous | Undo | — | transactions "Populate IDs", "Reset IDs" |

Where the value lives:

- A trim or cutout shows the ID of the profile it is made from. Populate IDs writes the profile (the *source*,
  `profile_source`) and the selected piece; the other trims and cutouts copy it on their next recompute
  (`_update_structure_data`). Populate IDs and Reset IDs do not recompute (`# App.ActiveDocument.recompute()` is
  commented out in both).
- A trim or cutout whose profile was deleted has no source left: the last piece under it holds the ID
  (`populate_ids.py:lost_base`, `profile_source`).
- A piece in error, or one that cannot be measured, is numbered too, with an ID of its own
  ([identical pieces](data.md#identical-pieces)).
- A Profile Pattern copy never gets its own ID: selecting it numbers its piece, then `sync_copies` copies the value
  (`set_profile_pid`, `originals`).
- A link's ID is its own `PID`. An `App::Link` without that property would read the linked object's `PID`, so
  `own_pid` and `piece_id` check `PropertiesList` first.

## Balloon

```mermaid
stateDiagram-v2
    [*] --> Placed: Create Balloons (piece has ID, no balloon in this view)
    Placed --> Placed: Refresh Balloons (piece found)
    Placed --> Orphan: piece deleted
    Orphan --> Orphan: Refresh Balloons (counted as not found)
    Placed --> [*]: user deletes balloon
    Orphan --> [*]: user deletes balloon
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| none | Placed | Create Balloons | `piece_id(o)` not empty and `o.Name` not among the view's `TargetName`s | `create_balloons`, `create_balloon` |
| Placed | Placed | Refresh Balloons | `Document.getObject(TargetName)` found | `refresh_balloons` → `place_balloon(b, o)` (arrow and text only; the bubble stays) |
| Placed | Orphan | piece deleted | — | no code: `TargetName` is a plain string |
| Orphan | Orphan | Refresh Balloons | piece not found | `refresh_balloons` (`missing`, "Piece not found: {}.") |

## Piece table

```mermaid
stateDiagram-v2
    [*] --> Shown: Piece Table, rows > 0, no table for these views
    Shown --> Shown: Piece Table on the same views, rows > 0
    Shown --> Shown: Piece Table, the user changed the table (new sheet in the view, the old one stays)
    Shown --> Shown: Piece Table, no row (left unchanged)
    Shown --> [*]: user deletes view or sheet
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| none | Shown | Piece Table | `table_rows` gives rows; `find_table` finds no table with the same sorted `SourceViews` and a `Source` | `create_piece_table` → `add_table`, `write_table` |
| Shown | Shown (rewritten) | Piece Table | same view set (any order), rows > 0 | `create_piece_table` (`existing`), `write_table` → `write_list` replaces the table it wrote and keeps the user's cells |
| Shown | Shown (new sheet) | Piece Table | same view set, rows > 0, and `why_not_replaced` gives a reason | `write_list` leaves the old sheet as it is and warns; `create_piece_table` sets the view's `Source` to the new one |
| Shown | Shown (unchanged) | Piece Table | no piece has an ID | `create_piece_table`: `if rows:` false, message "No piece with ID." |

## BOM and Cut List sheets

```mermaid
stateDiagram-v2
    [*] --> Written: Create BOM, no sheet selected
    Written --> Overwritten: Create BOM with BOM sheet first, Cut List second
    Overwritten --> Overwritten: Create BOM again on them
    Written --> Kept: Create BOM on it, something of the user could be lost
    Overwritten --> Kept: Create BOM on it, something of the user could be lost
    Written --> Written: model changes (no update)
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| none | Written | OK in Create BOM | selection has only frame objects | `CreateBOMTaskPanel.accept` → `make_bom`, `make_cut_list` (new `Spreadsheet::Sheet`) |
| Written | Overwritten | OK in Create BOM | ≥ 2 objects selected; `sel[0]` (and `sel[1]`) are sheets; `why_not_replaced` gives no reason | `accept` (`bom_spreadsheet`, `cutlist_spreadsheet`) → `write_list`: replaces the list recorded in `WrittenList`, keeps the user's cells |
| Written, Overwritten | Kept | OK in Create BOM | the same, and `why_not_replaced` gives a reason | `write_list`: the sheet is not touched, the list goes to a new one (Written), warning in the Report view |

`why_not_replaced` gives a reason when the sheet has cells and no `WrittenList` (the user's, or made by an earlier
version), when a cell of `WrittenList` has another content now (edited, moved, or its rows or columns inserted,
removed or sorted), or when a cell of the old or the new list is merged or bound to other cells, or the new list
needs one the user wrote in. An empty sheet has none. The BOM and the Cut List decide apart.

The record is the hidden [`WrittenList`](data.md#how-a-list-is-written). A list made by a version without it is
therefore Kept the first time it is made again.

## Findings

- **The record does not say which list it holds.** `accept` gives the first selected object to the BOM and the
  second to the Cut List, each when it is a sheet, and `why_not_replaced` compares only cells. With *Generate Cut
  List* on, a BOM sheet selected second (after a piece) is replaced by the Cut List without a warning, and so is any
  other list MaxProFrame wrote.
- **Two sheets and no piece empty the lists.** `accept` drops the sheets from the selection and `all()` of nothing is
  true, so the BOM, and the Cut List when asked for, are replaced by lists without pieces
  (`create_bom_tool.py:CreateBOMTaskPanel.accept`). Undo brings them back.
- **A trim that lost its profile does not reserve its ID.** `_utils.py:get_profiles_and_links_from_document` lists
  profiles, pattern copies and Folded Bars, not trims or cutouts, so numbering other pieces can give the same ID again.
- **A plain link to a profile gets no `PID` of its own.** `populate_ids.py:add_link_properties` tests `hasattr`, and an
  `App::Link` answers with the `PID` of what it links (`own_pid`).
  > Inferred: Populate IDs then writes the ID of the link on the linked profile. Not run.
- **A Piece Table with no IDs is not refreshed.** After Reset IDs, running Piece Table on the same views shows "No
  piece with ID." and leaves the old rows in the existing table (`create_piece_table`, `if rows:`).
- **Refresh writes an empty balloon.** After Reset IDs, Refresh Balloons sets `Text = piece_id(obj)`, that is `""`;
  Create Balloons would have skipped that piece (`place_balloon`, `create_balloons`).
- **Include Count needs Group IDs.** The count is written only inside the `if group_ids_for_identical` branch of
  `populate_ids`; the panel lets *Include Part count in PID* be checked alone and then ignores it. The tutorial
  documents the dependency ("with Group profiles ID if identical").
- **A deleted sheet orphans its table view.** `find_table` skips a `PieceTableView` whose `Source` is `None`, so the
  next run adds a new sheet and view, and the old view stays on the page.
- **Hidden pieces inside a Part are invisible to Output.** Both walkers read only visible children of an
  `App::Part` (`_utils.py:get_profiles_and_links_from_object`, `create_bom.py:traverse_assembly`; code comment
  "TODO: Fix this ugly way"). A hidden piece gets no ID, balloon, table row or BOM row.

## Open questions

- Should Piece Table clear (or delete) an existing table when no piece has an ID? TBD (owner: sclMAX)
- Should Refresh Balloons skip or flag a piece whose ID was cleared? TBD (owner: sclMAX)

See also: [README](README.md) · [Data](data.md) · [Flows](flows.md)
