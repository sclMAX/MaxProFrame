---
title: Output — flows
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
  - freecad/maxproframe/utilities.py
  - freecad/maxproframe/folded_bar.py
verified: 0e7f30c
status: current
---

# Output — flows

None of these flows retries: on a failure the user fixes the input and runs the command again. Undo works because
each flow writes inside one document transaction.

## Populate IDs

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant P as PopulateIDsTaskPanel
    participant Pref as Preferences
    participant G as populate_ids
    participant D as Document
    U->>P: Populate IDs (selection of pieces, groups, Parts)
    P->>Pref: read last options
    P->>P: snapshot selection into profiles and links
    P->>D: openTransaction "Populate IDs"
    U->>P: OK
    alt first letter or prefix invalid
        P-->>U: panel message, accept returns False
    else options valid
        P->>Pref: save options
        P->>D: list document profiles and links
        P->>D: add PID, MaxProFrameVersion to links lacking them
        P->>G: populate_ids(selection, document, options)
        G->>G: reserved IDs, strategy, IdGenerator per kind
        G->>D: write PID on sources, selected pieces, pattern copies
        opt Group IDs and Include Count
            G->>D: write count on every piece carrying an assigned ID
        end
        P->>D: commitTransaction
    end
    U->>P: Cancel (any time)
    P->>D: abortTransaction
```

- The selection is read once, when the panel opens: "clicks while it is open change nothing"
  (`PopulateIDsTaskPanel.__init__`). `IsActive` requires a selection made only of fusions, Parts, groups, profiles,
  trims, cutouts, Folded Bars or links.
- Reserved IDs (`populate_ids`): none with *Allow duplicated*; with *Fill when available (selection)* only the IDs
  kept in the selection; otherwise the IDs of the whole document, minus the selection's own IDs unless *Keep
  existing*. Profiles and links share one set when both use numbers or both letters.
- Strategy: `fill_gaps` for both "Fill" schemes, `continue` (max + 1), or `start_at` the first number or letter
  (`IdGenerator`). Taken values are skipped in all three.
- With *Group IDs*, identical profiles share one ID (`group_identical_profiles`: same family, material and size,
  and solids with the same face count, volume, area and principal moments within `SHAPE_TOLERANCE = 1e-6`); links
  share one per (linked label, price).
- > Inferred: an exception inside `populate_ids` (for example `ValueError("Wrong numbering_type")`) leaves
  > `accept` without a commit; the transaction stays open until Cancel aborts it.

## Reset IDs

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant R as ResetIDsCommand
    participant D as Document
    U->>R: Reset IDs (selection)
    R->>R: ids_to_clear(profiles, links)
    alt nothing to clear
        R-->>U: status bar and Report "The selection has no IDs to reset."
    else IDs found
        R->>U: Yes/No "Reset the IDs of the selection?" (default No)
        alt No
            R-->>U: nothing changes
        else Yes
            R->>D: openTransaction "Reset IDs"
            R->>D: PID = "" on sources, pieces, copies, links with own PID
            R->>D: commitTransaction
            R-->>U: status "IDs cleared: n (Ctrl+Z to undo)", Report lists label and old ID
        end
    end
```

`ids_to_clear` counts a trim or cutout and its source profile as two, and includes the pattern copies that would
lose their ID.

## Create Balloons

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as CreateBalloonsCommand
    participant V as ViewPicker
    participant B as create_balloons
    participant D as Document
    U->>C: Create Balloons
    alt a wait is pending for this command
        C->>V: cancel_view_pick, stop
    else more than one view selected
        C-->>U: status "More than one TechDraw view is selected: select one."
    else no view selected
        C->>V: pick_view (status prompt, no timeout)
        alt Esc or selection outside TechDraw
            V-->>U: status "Cancelled."
        else detail view clicked
            V-->>U: status, keeps waiting
        else view clicked
            V->>B: create_balloons(view, selected pieces or None)
        end
    else one view selected
        C->>B: create_balloons(view, selected pieces or None)
    end
    B->>B: pieces of view sources, split already marked, with ID, without ID
    opt some pieces with ID
        B->>D: apply_in_transaction "Create Balloons": one balloon each
        alt exception
            D-->>U: abort, Report error, status "Create Balloons: error"
        end
    end
    B-->>U: status counts, Report names pieces without ID
```

- A piece without ID gets no balloon. It is counted as "Without ID: n (run Populate IDs)." and its label goes to the
  Report view (`create_balloons`).
- Pieces selected together with the view (or before clicking the command) limit the balloons to those pieces.
- The view must be a `TechDraw::DrawViewPart` that is not a detail view and that sits on a page, directly or through
  a projection group or clip (`is_usable_view`, `find_page`).
- **Refresh Balloons** uses the same picker. It takes selected balloons, else all balloons of the selected views,
  else the clicked view's balloons. Then, in transaction "Refresh Balloons", it re-places each balloon whose
  `TargetName` still exists and counts the others as "Piece not found" (`refresh_balloons`).

## Piece Table

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as CreatePieceTableCommand
    participant T as create_piece_table
    participant R as piece_table
    participant D as Document
    U->>C: Piece Table (views selected, or pick one view)
    C->>T: create_piece_table(views)
    T->>R: table_rows(views)
    R-->>T: rows by ID, pieces listed, pieces without ID
    T->>D: find_table(views) by sorted SourceViews
    alt no row
        T-->>U: status "No piece with ID."
    else rows
        T->>D: apply_in_transaction "Piece Table"
        alt no table yet
            D->>D: add PieceTable sheet and PieceTableView on page of first view
        end
        D->>D: write_table, CellStart A1, CellEnd, recompute sheet and view
        alt exception
            D-->>U: abort, Report error, status "Piece Table: error"
        else done
            T-->>U: status "Piece table created" or "refreshed", rows and pieces
        end
    end
    opt pieces without ID
        T-->>U: append "Without ID: n (run Populate IDs)." and list labels in Report
    end
```

The picker is the one of Create Balloons; on a detail view it shows "A detail view gets no table: click another
view (Esc to cancel)." Selected views are used as they are; the picker always gives one view.

## BOM and Cut List

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant P as CreateBOMTaskPanel
    participant B as create_bom
    participant F as best_fit
    participant D as Document
    U->>P: Create BOM
    P->>D: openTransaction "Make BOM"
    U->>P: OK
    P->>P: read selection now, sel[0] and sel[1] sheets become targets
    alt selection has other objects
        P->>D: abortTransaction, accept returns False
    else frame objects only
        P->>P: save options to preferences
        P->>B: traverse_assembly per object
        B-->>P: profile rows, link rows (Folded Bar warns if over stock)
        P->>B: group (optional), make_bom
        B->>D: write BOM sheet and Legend
        opt Generate Cut List
            P->>F: best_fit_decreasing(stock length, parts) per material-family-size
            alt a piece plus kerf longer than stock
                F-->>P: ValueError "Can't fit ..." (not caught)
            else packed
                P->>B: make_cut_list(stocks)
                B->>D: write blocks, statistics, Legend
            end
        end
        P->>D: commitTransaction, recompute
    end
    U->>P: Cancel
    P->>D: abortTransaction
```

- The selection is read on OK, unlike Populate IDs. A Folded Bar longer than `Stock Length` prints a warning while
  the rows are read (`traverse_assembly` → `folded_bar.warn_if_longer_than_stock`), even without a Cut List.
- Stock length and kerf come from the panel (`stock_length_sb`, an integer box from 0 to 999999999, and `kerf_sb`);
  their saved defaults are in [config](../../operations/config.md#output).
- **Failure path, not handled.** `Stock.add_part` raises when `length + kerf` exceeds the stock length, so a Folded
  Bar over the stock, any piece with a stock length of 0, or a long piece stops `accept` after the BOM sheet was
  written.
  > Inferred: FreeCAD reports the traceback and keeps the panel open with the transaction still open; Cancel aborts
  > it and removes the BOM sheet.
- > Inferred: after the "other objects" path, the transaction is already aborted but the panel stays open; a second
  > OK then writes outside any transaction, so Undo cannot remove it.

## Export TechDraw

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant E as ExportTechDrawCommand
    participant TD as TechDrawGui
    U->>E: Export all TechDraw Pages as PDF
    alt document saved
        E->>U: folder dialog at the document folder
        U-->>E: folder, or empty string on Cancel
    else never saved
        E->>E: out_dir = user app data dir, no dialog
    end
    loop each TechDraw::DrawPage
        E->>TD: exportPageAsPdf(page, out_dir/label.pdf)
    end
    E-->>U: Report "Exported: path" per page, "All TechDraw pages exported."
```

The file name is the page label with every character other than letters, digits, space, `.` and `_` removed.
**Finding:** `getExistingDirectory` returns `""` when the dialog is cancelled, and the code does not check it, so
Cancel still exports, into a path relative to the process working directory. Existing files are not checked, and
two labels that clean to the same name write to the same file.

## Attached Link

`LinkCommand.Activated` opens "Create Links", makes one link per distinct root (`_utils.getRootObject`: a PartDesign
feature becomes its Body), recomputes, opens the attachment editor for each, then commits.
> Inferred: with several roots the loop asks FreeCAD to show a second task dialog while the first is open, which
> FreeCAD refuses; selecting one root at a time avoids it.

## Messages

Messages this feature shows that the [error catalog](../../operations/errors.md) does not list yet (all
`translate("MaxProFrame", …)`):

| Message | Code | Channel |
|---|---|---|
| `A prefix cannot end in a letter when its IDs use letters, or in a digit when they use numbers.` / `A prefix cannot end in " x" when its IDs use numbers: …` | `PopulateIDsTaskPanel.accept` | panel |
| `The selection has no IDs to reset.` / `IDs cleared: {} (Ctrl+Z to undo)` | `ResetIDsCommand.Activated` | status bar, Report |
| `Balloons created: {}.` + `Already had a balloon: {}.` + `Without ID: {} (run Populate IDs).` | `create_balloons` | status bar |
| `Balloons refreshed: {}.` + `Piece not found: {}.` | `refresh_balloons` | status bar |
| `More than one TechDraw view is selected: select one.` | `CreateBalloonsCommand.Activated` | status bar |
| `Click a TechDraw view (Esc to cancel).` / `Cancelled.` / `A detail view gets no balloons: …` | `ViewPicker` | status bar, no timeout while waiting |
| `Piece table created. Rows: {}. Pieces: {}.` / `Piece table refreshed. …` / `No piece with ID.` | `create_piece_table` | status bar |
| `<title>: <error>` for "Piece Table" too | `apply_in_transaction` | Report error, status bar |
| `Can't fit {name} ({length}) in {stock}` (not translated) | `best_fit.py:Stock.add_part` | uncaught `ValueError` |

## Open questions

- Should Create BOM catch the `Can't fit` error and report the piece instead of stopping? TBD (owner: sclMAX)
- Should Export TechDraw stop on Cancel, and ask before overwriting files? TBD (owner: sclMAX)
- Should Attached Link with several roots open the attachment editor once, or one at a time? TBD (owner: sclMAX)

See also: [README](README.md) · [Data](data.md) · [States](states.md)
