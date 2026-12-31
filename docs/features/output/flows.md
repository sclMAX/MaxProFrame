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
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/resources/ui/create_bom.ui
verified: 5027b899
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
        P->>D: add PID, MaxProFrameVersion to selected links lacking them
        P->>G: populate_ids(selection, document, options)
        G->>G: check prefixes and start, reserved IDs, IdGenerator per kind
        G-->>U: Report warning per lost link, piece in error or not measured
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
- With *Group IDs*, [identical pieces](data.md#identical-pieces) share one ID (`group_identical_profiles`); the left-hand
  and the right-hand version of a bent piece or of a Folded Bar get two. Links share one per (linked label, price); a
  link that lost what
  it shows gets its own.
- A bent piece whose holes or cutouts cannot be measured does not stop the run: it gets an ID of its own and a warning
  (`warn_not_measured`). They are measured only when another piece is bent alike.
- Refused values: the panel checks prefixes and first letter first, and the number box starts at 1. `populate_ids`
  checks them again, with the numbering type, the scheme and the object names, and raises `ValueError` before it writes
  anything (`check_prefix`, `check_start`, `_utils.py:check_choice`, `resolve_object`).
- > Inferred: an unexpected exception inside `populate_ids` leaves `accept` without a commit; the transaction stays
  > open until Cancel aborts it.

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
  **Finding:** a Folded Bar does not: `is_balloon_piece` leaves it out, so a view selected with only a Folded Bar gets
  balloons on all its pieces.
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
        T->>R: write_table, by write_list
        alt nothing of the user at risk
            R->>D: replace the old table in its sheet
        else
            R->>D: leave the sheet, write a new PieceTable sheet
            R-->>U: Report warning "... was kept as it is"
        end
        T->>D: Source, CellStart A1, CellEnd, recompute sheet and view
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

A refresh keeps what the user wrote beside or below the table ([how a list is written](data.md#how-a-list-is-written)).
When the table goes to a new sheet, the view on the page shows that one, the old sheet stays in the document, and the
status bar still says "refreshed".

## BOM and Cut List

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant P as CreateBOMTaskPanel
    participant B as make_bom_from_objects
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
        P->>B: objects, options, target sheets
        B->>B: check objects, traverse_assembly per object, group (optional)
        B-->>U: Report warning per piece in error, lost link, Folded Bar over stock
        opt Generate Cut List
            B->>F: best_fit_decreasing(stock length, parts) per material-family-size
            opt a piece plus kerf longer than stock
                F-->>P: PieceTooLong, nothing written
                P-->>U: names the piece in the panel, which stays open
            end
        end
        B->>D: make_bom, write_list: replace the old list, or a new sheet
        opt Generate Cut List
            B->>D: make_cut_list, write_list: replace the old list, or a new sheet
        end
        B-->>P: the sheets written
        P->>D: commitTransaction, recompute
    end
    U->>P: Cancel
    P->>D: abortTransaction
```

- The selection is read on OK, unlike Populate IDs. A Folded Bar longer than `Stock Length` prints a warning while
  the rows are read (`traverse_assembly` → `folded_bar.warn_if_longer_than_stock`), even without a Cut List.
- To make the lists again, the BOM sheet is selected first and the Cut List sheet second. Each list replaces its own old
  one, or goes to a new sheet with a warning when something of the user could be lost
  ([states](states.md#bom-and-cut-list-sheets)); the two decide apart.
- A selection the BOM cannot list, such as a sheet alone, closes nothing and shows no message
  (`CreateBOMTaskPanel.accept` returns False). `make_bom_from_objects` raises `ValueError` for it, and for one sheet
  given for both lists, before it writes anything.
- A piece in error does not stop the lists; `traverse_assembly` names it once per run, also with Profile Pattern copies
  (`create_bom.py:listed`).
- Stock length and kerf come from the panel (`stock_length_sb`, an integer box from 0 to 999999999, and `kerf_sb`);
  their saved defaults are in [config](../../operations/config.md#output).
- **A piece longer than the stock.** `Stock.add_part` raises `PieceTooLong` when `length + kerf` exceeds the stock
  length: a Folded Bar over the stock, any piece with a stock length of 0, or a long piece. The bars are packed before
  the BOM is written, so nothing changes in the document. `accept` names the piece in the panel and returns False: the
  panel stays open with its transaction, and OK works again once the values fit. A script gets the `ValueError`.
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
feature becomes its Body) with `makeLink`, which recomputes, then commits. With one root it opens
the attachment editor on its link; with several it opens none, since the editor attaches one link and FreeCAD shows one
panel at a time. The command is disabled while a panel is open.

## Messages

Only Create BOM uses `error_messages.py` (`tell`, for a piece longer than the stock). Populate IDs shows its refusals in its own panel label
(`PopulateIDsTaskPanel._show_message`), not in the Report view, and OK stays enabled. The balloon and table commands
have no panel: their results go to the status bar for 10 s, their failures there and to the Report view. Warnings about
pieces and sheets go only to the Report view, while the command goes on.

Messages this feature shows that the [error catalog](../../operations/errors.md) does not list yet
(`translate("MaxProFrame", …)` unless noted):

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
| `{}: this piece is in error ({}): its length, cuts and bends here are those of its last valid recompute, or 0.` | `populate_ids.py:warn_if_in_error` (Populate IDs, BOM, Piece Table) | Report warning |
| `{}: what this link shows was deleted, or its file was not found.` | `populate_ids.py:warn_lost_link` (the same three) | Report warning |
| `{}: what its holes and cutouts take off could not be measured ({}): it was not compared with the other pieces, and has an ID of its own.` | `populate_ids.py:warn_not_measured` | Report warning |
| `{} was kept as it is: {}. The new list is in {}.`, with the reason: `it has cells and no record of a list made by MaxProFrame`, `cell {} of its list was changed`, `cell {} is merged or bound to other cells` or `you wrote in cell {}, which the new list needs` | `create_bom.py:write_list`, `why_not_replaced` (BOM, Cut List, Piece Table) | Report warning |
| `The {profiles or links} prefix '{}' cannot end in a letter …` / `… cannot end in " x" when its IDs use numbers: …` (not translated) | `populate_ids.py:check_prefix` | `ValueError`, scripts |
| `start number must be a whole number ≥ 1, got …` / `start letter must be letters A-Z, such as A or AA, got …` (not translated) | `populate_ids.py:check_start` | `ValueError`, scripts |
| `Not a piece, group, Part or fusion: {}. …` / `The sheet '{}' is given for both lists: …` (not translated) | `create_bom.py:make_bom_from_objects` | `ValueError`, scripts |
| `{} ({}) plus the kerf is longer than the stock ({}): no list was made.` | `CreateBOMTaskPanel.accept` | panel, Report |
| `Can't fit {name} ({length}) in {stock}` (not translated) | `best_fit.py:PieceTooLong` | `ValueError`, scripts |

## Open questions

- Should Export TechDraw stop on Cancel, and ask before overwriting files? TBD (owner: sclMAX)

See also: [README](README.md) · [Data](data.md) · [States](states.md)
