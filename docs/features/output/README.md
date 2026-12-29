---
title: Output — IDs, balloons, piece table, BOM and cut list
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
  - freecad/maxproframe/cut_ends.py
  - freecad/maxproframe/create_link.py
  - freecad/maxproframe/utilities.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/user_units.py
  - freecad/maxproframe/expression_fields.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/resources/ui/populate_ids.ui
  - freecad/maxproframe/resources/ui/create_bom.ui
verified: c87fbb4f
status: current
---

# Output

Output turns a finished frame into what the shop needs. It numbers the pieces, marks them on TechDraw drawings,
lists them in spreadsheets, packs them into stock bars for the saw, and exports the drawings as PDF. Every command
reads the pieces the other features build: [profiles](../profiles/README.md), [cuts](../cuts/README.md),
[cutouts and holes](../cutouts-and-holes/README.md), [folded bars](../folded-bars/README.md) and the copies of a
[profile pattern](../profile-pattern/README.md). Terms such as *PID*, *tape length*, *stock length* and *kerf* are
defined in the [glossary](../../glossary.md).

| Command | Name in the UI, shortcut | Does | Code |
|---|---|---|---|
| `MaxProFrame_PopulateIDs` | Populate IDs, `M, U` | Task panel. Writes a piece ID (`PID`) on the selected profiles and links, with numbering options. | `populate_ids_tool.py:PopulateIDsCommand`, `PopulateIDsTaskPanel`; `populate_ids.py:populate_ids` |
| `MaxProFrame_ResetIDs` | Reset IDs | Asks for confirmation, then clears the IDs of the selection. | `populate_ids_tool.py:ResetIDsCommand`; `populate_ids.py:ids_to_clear`, `reset_ids` |
| `MaxProFrame_CreateBalloons` | Create Balloons, `M, O` | One TechDraw balloon with the ID of each piece of a view that has none yet. | `create_edit_balloons_tool.py:CreateBalloonsCommand`, `create_balloons` |
| `MaxProFrame_RefreshBalloons` | Refresh Balloons | Moves the arrows to their pieces and rewrites the texts with the current IDs. | `create_edit_balloons_tool.py:RefreshBalloonsCommand`, `refresh_balloons` |
| `MaxProFrame_CreatePieceTable` | Piece Table | Spreadsheet of the pieces of one or more views (one row per ID), shown on the page; refreshed when run again on the same views, without touching the cells the user added. | `create_piece_table_tool.py:CreatePieceTableCommand`; `piece_table.py:table_rows`, `write_table` |
| `MaxProFrame_CreateBOM` | Create BOM, `M, B` | Task panel. Writes the BOM sheet and, on request, the Cut List sheet with pieces packed into stock bars; on existing sheets it replaces their old list. | `create_bom_tool.py:CreateBOMCommand`, `CreateBOMTaskPanel`; `create_bom.py:make_bom_from_objects`; `best_fit.py` |
| `MaxProFrame_Link` | Attached Link, `M, K` | An `App::Link` with attachment, `PID` and version, to a part placed in an assembly (for example a laser-cut part). | `create_link.py:LinkCommand`, `makeLink`, `add_link` |
| `MaxProFrame_ExportTechDraw` | Export all TechDraw Pages as PDF, `M, T` | One PDF per TechDraw page of the active document. | `utilities.py:ExportTechDrawCommand` |

The commands sit in the toolbars `toolbox_output` (the first six), `toolbox_part` (`MaxProFrame_Link`) and
`toolbox_utilities` (`MaxProFrame_ExportTechDraw`) of `init_gui.py:MaxProFrame`. The step-by-step user guide is
[docs/tutorial.md](../../tutorial.md): sections
[Naming/Referencing your Profiles/Links](../../tutorial.md#namingreferencing-your-profileslinks),
[Create Balloons inside TechDraw](../../tutorial.md#create-balloons-inside-techdraw),
[Piece Table inside TechDraw](../../tutorial.md#piece-table-inside-techdraw), [BOM Tool](../../tutorial.md#bom-tool)
(with "About Length" and "About Angles") and, for folded bars,
[BOM, cut list and IDs](../../tutorial.md#bom-cut-list-and-ids). This folder explains how the commands are built.

## Components (C4 level 3)

All components run in the FreeCAD GUI process: see [C4 context](../../architecture/c4-context.md).

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI: Output commands"]
        pidc["PopulateIDsTaskPanel / ResetIDsCommand"]
        ballc["Create / Refresh Balloons commands"]
        picker["ViewPicker"]
        tabc["CreatePieceTableCommand"]
        bomc["CreateBOMTaskPanel"]
        linkc["LinkCommand"]
        expc["ExportTechDrawCommand"]
    end
    subgraph model["Output model code"]
        pid["populate_ids: IdGenerator, populate_ids"]
        rows["piece_table: table_rows, write_table"]
        bom["create_bom: make_bom_from_objects, make_bom, make_cut_list"]
        wl["create_bom: write_list"]
        fit["best_fit: best_fit_decreasing"]
        ends["cut_ends (cuts feature)"]
        walk["_utils: get_profiles_and_links_from_object"]
    end
    td["TechDraw (FreeCAD module)"]
    sheet["Spreadsheet (FreeCAD module)"]
    prefs["Preferences Mod/MaxProFrame"]
    pidc --> pid
    pidc --> walk
    ballc --> picker
    tabc --> picker
    ballc --> walk
    tabc --> rows --> walk
    rows --> ends
    bomc --> bom --> ends
    bom --> fit
    bom --> pid
    rows --> pid
    ballc -->|"DrawViewBalloon"| td
    tabc -->|"DrawViewSpreadsheet"| td
    rows --> wl
    bom --> wl
    wl --> sheet
    expc -->|"exportPageAsPdf"| td
    pidc --> prefs
    bomc --> prefs
```

| Component | Responsibility | Code |
|---|---|---|
| PopulateIDsTaskPanel | Loads `populate_ids.ui`, restores the options from the preferences, takes the selection when it opens, validates the first letter and prefixes on OK, saves the options, calls `populate_ids`. Transaction "Populate IDs". | `populate_ids_tool.py:PopulateIDsTaskPanel` |
| populate_ids | Refuses a bad prefix or start, picks the reserved IDs, the strategy and the generators, groups identical pieces, writes `PID` and the optional count. | `populate_ids.py:populate_ids`, `IdGenerator`, `group_identical_profiles`, `update_counts` |
| bent_shape, same_bends, same_cuts | Read a [bent piece](../profiles/README.md) and tell whether two are the same one, left and right hand apart ([rules](data.md#identical-pieces)). Shared by Populate IDs, the BOM, the Cut List and the Piece Table. | `populate_ids.py:bent_shape`, `same_bends`, `cut_moments`, `same_cuts` |
| set_profile_pid, sync_copies | Write an ID on the profile a piece is made from (its *source*) and on the selected piece, then on its pattern copies. | `populate_ids.py:set_profile_pid`, `profile_source`, `sync_copies` |
| ResetIDsCommand | Counts the IDs to clear, asks Yes/No, clears them in transaction "Reset IDs", lists them in the Report view. | `populate_ids_tool.py:ResetIDsCommand`; `populate_ids.py:ids_to_clear`, `reset_ids`, `own_pid` |
| Balloon commands | Find the pieces of a view, create a `TechDraw::DrawViewBalloon` per piece with an ID and no balloon, or re-place existing balloons. | `create_edit_balloons_tool.py:create_balloons`, `create_balloon`, `place_balloon`, `refresh_balloons` |
| ViewPicker | Waits for one click on a TechDraw view (Esc or a selection outside TechDraw cancels); shared by the balloon and piece table commands. | `create_edit_balloons_tool.py:ViewPicker`, `pick_view`, `cancel_view_pick` |
| apply_in_transaction | Runs a change as one undo step; on an exception aborts it and reports the error. | `create_edit_balloons_tool.py:apply_in_transaction` |
| Piece table | Builds the rows (ID order) and writes them with `write_list` into a `Spreadsheet::Sheet` shown by a `TechDraw::DrawViewSpreadsheet` that remembers its views. | `piece_table.py`; `create_piece_table_tool.py:create_piece_table`, `find_table`, `add_table` |
| CreateBOMTaskPanel | Loads `create_bom.ui`, restores and saves the options, takes the target sheets from the selection and calls `make_bom_from_objects`. Transaction "Make BOM". | `create_bom_tool.py:CreateBOMTaskPanel` |
| create_bom | Reads each piece into a row (`traverse_assembly`), groups rows, has the pieces packed, writes both sheets and their legend, formats numbers, in the units of the user when the panel asks for them (`user_units`). Runs without the GUI. | `create_bom.py:make_bom_from_objects`, `make_bom`, `make_cut_list` |
| user_units | The unit, size and decimals the lists and the library manager show for the unit schema of FreeCAD; what is stored stays in mm and kg. | `user_units.py:ListUnits`, `SCHEMA_UNITS`, `user_list_units` |
| write_list | Replaces the list a sheet has, or leaves the sheet alone and writes a new one when something of the user could be lost. | `create_bom.py:write_list`, `why_not_replaced` |
| best_fit | Best-fit-decreasing packing of pieces (length + kerf) into stock bars. | `best_fit.py:CutPart`, `Stock`, `best_fit_decreasing` |
| cut_ends | Cut angle text and Ends symbol read from the finished solid, for a bent piece from its straight bar. Documented in [cuts](../cuts/data.md#cut-angles). | `cut_ends.py:cut_ends` |
| LinkCommand | Creates one Attached Link per root object of the selection (`makeLink`, which runs without the GUI) and opens the attachment editor. Transaction "Create Links". | `create_link.py:LinkCommand` |
| ExportTechDrawCommand | Asks for a folder and exports every `TechDraw::DrawPage` with `TechDrawGui.exportPageAsPdf`. | `utilities.py:ExportTechDrawCommand` |

> Inferred: `best_fit.py` is listed among the profile files elsewhere, but `create_bom.py` is its only importer,
> so it belongs here (see the note in [profiles](../profiles/README.md)).

## Which objects count as pieces

All commands except Export walk the selection or the view sources with the same rules
(`_utils.py:get_profiles_and_links_from_object`, and its copy `create_bom.py:traverse_assembly`):

- A fusion (`Part::MultiFuse`), a group, or an `App::Part` is opened. Inside an `App::Part`, only **visible**
  children whose parent group is that Part are read (code comment: "It makes it mandatory to have visible object
  when generating BOM").
- A profile, a trim, a cutout, a Folded Bar and a Profile Pattern copy count as pieces. An Unfolded Bar and the
  pieces folded into a bar are skipped: "the bar is the piece".
- Any other `App::Link` with `AttachmentOffset` (`_utils.py:is_link`) counts as a link. In the BOM, a plain
  `Part::` or `PartDesign::` object counts as a part without ID (`traverse_assembly`, `is_part_or_part_design`).
- A link that shows nothing (what it linked was deleted, or its file was not found: `populate_ids.py:is_lost_link`) is
  named in the Report view and stops nothing. The BOM lists it under Parts, without a Part/Type, with *Include Links*.
  A Profile Pattern copy whose piece was deleted is such a link: it is no longer a piece and gets no ID
  (`populate_ids.py:originals`).
- A piece in error is still a piece: it is named in the Report view with its reason (`populate_ids.py:bent_shape`,
  `warn_if_in_error`) and listed with the values of its last valid recompute, or 0.
  A cut whose target is in error counts as one, though FreeCAD reports it as valid: "what it is trimmed to, X, is in
  error (…)" (`_unseen_error`).

## Depends on / used by

- **Uses**: [profiles](../profiles/README.md) (`PID`, `Length`, `Price`, `ApproxWeight`, `Material`, `Family`,
  `CatalogFamily`, `SizeName`, `CustomProfile`, and the bends of a bent piece), [cuts](../cuts/README.md)
  (`cut_ends`, `CuttingAngleA/B`,
  trims copy `PID` on recompute), [cutouts and holes](../cutouts-and-holes/README.md) (cutouts copy `PID`),
  [folded bars](../folded-bars/README.md) (`DevelopedLength`, `folded_bar.warn_if_longer_than_stock`),
  [profile pattern](../profile-pattern/README.md) (copies are made by `create_link.add_link`; their `PID` follows the
  piece), `_utils.py` helpers, and the FreeCAD modules TechDraw, TechDrawGui, Spreadsheet, Assembly (imported by
  `create_bom.py`) and AttachmentEditor (imported by `create_link.py:LinkCommand.Activated` only).
- **Used by**: the shop and drawing workflows of the user. `create_link.add_link` is also called by
  `profile_pattern.py` to make pattern copies. Scripts call `populate_ids`, `reset_ids`, `make_bom_from_objects`,
  `make_bom`, `make_cut_list` and `makeLink` directly ([scripting](../../scripting.md#piece-ids-bom-and-cut-list)), and
  AI agents reach `make_bom_from_objects` through `agent_tools.py:make_bom`.
- **Configuration**: the Populate IDs and BOM options (including `Stock Length` and `Kerf`) persist in the
  preference group; see [config](../../operations/config.md#output).
- **Errors**: the Output section of the [error catalog](../../operations/errors.md); the messages this feature shows
  are listed in [flows](flows.md#messages).

## Open questions

- Should Export TechDraw stop when the user cancels the folder dialog? See [flows](flows.md#export-techdraw).
  TBD (owner: sclMAX)
- Should the Cut List catch a piece longer than the stock length instead of raising? See
  [flows](flows.md#bom-and-cut-list). TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Config](../../operations/config.md) ·
[Errors](../../operations/errors.md) · [Glossary](../../glossary.md) · [Docs map](../../README.md)
