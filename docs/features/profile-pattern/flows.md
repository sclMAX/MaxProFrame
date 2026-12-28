---
title: Profile Pattern — flows
owner: sclMAX
sources:
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/create_profile_pattern_tool.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/error_messages.py
verified: 8c47f7fd
status: current
---

# Profile Pattern — flows

Panel rules (`create_profile_pattern_tool.py:ProfilePatternTaskPanel`):

- **The preview is the real object**, inside one open transaction; OK commits it, Cancel aborts it (`_open_transaction`,
  `accept`, `_discard`).
- **Picks preview at once, typing after a pause.** A pick schedules `_update_preview` with `QTimer.singleShot(0, …)`
  ("Never recompute during FreeCAD's selection observer dispatch", `addSelection`); a value change restarts a
  `GAP_DELAY_MS` (250 ms) single-shot timer (`_changed`).
- **No `RecomputeGate`.** Re-entry during its own recompute sets `_pending`; OK or Cancel during it is stored in
  `_deferred` and run afterwards (`_update_preview`, `_defer`). The shared gate used by the cut panels is described in
  [recompute and observers](../recompute-and-observers/README.md).
- **A failed recompute does not raise in the panel.** `_preview` catches the exception or reads
  `error_messages.py:failures` into `_error`, shown under the fields; OK stays blocked while it is set.

## Create a pattern

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as ProfilePatternCommand
    participant P as ProfilePatternTaskPanel
    participant D as FreeCAD document
    participant PP as ProfilePattern
    U->>C: MaxProFrame_ProfilePattern (selection optional)
    C->>P: ProfilePatternTaskPanel(_selected_items())
    P->>P: _add_items: first is_piece object is the piece, sub-elements go to _pick
    U->>P: click straight edge (and two faces for Between faces)
    P->>P: _pick via picked, element_kind
    P->>D: openTransaction "Create Profile Pattern"
    P->>D: make_profile_pattern(piece, edge)
    P->>PP: _apply_to: Piece, Mode, Count, Pitch, Sense, Edge, Faces
    P->>D: recompute
    D->>PP: execute
    alt recompute valid
        PP-->>P: status "Preview updated"
    else ValueError
        PP-->>P: _error shown, preview kept
    end
    alt OK
        U->>P: OK
        P->>P: _problem empty, _update_preview(force=True), no _error
        P->>D: commitTransaction (one Undo step)
    else OK with a problem or error
        P-->>U: message, panel stays open
    else Cancel
        U->>P: Cancel
        P->>D: abortTransaction, else removeObject; offsets put back; recompute
    end
```

Rules from `_pick` and `_pick_piece`: a copy of a pattern is refused as piece, edge or face ("Click the piece itself,
not a copy of a pattern.", "Click the frame, not a copy of the pattern."); faces on the piece or its trim chain are
refused ("The faces must not be on the piece: it moves between them."). In Between faces the preview waits until two
faces are picked and the guards pass (`_preview`: "the preview stays as it was").

The panel makes the pattern through the factory of the next section, so a refusal of the factory (an edge deleted since
it was clicked) also shows as `_error`, and nothing is made.

## Create a pattern from a script

`profile_pattern.py:make_profile_pattern` works with or without the GUI. It opens no transaction and does not recompute:
the copies are made by the caller's next recompute. The checks run in this order, before anything is made; each one that
fails raises `ValueError`.

| Argument | Accepted | Refused | Code |
|---|---|---|---|
| `piece` | an object, or its Name or Label in `doc` (default: the active document) | a name no object has, or a Label several objects share | `_utils.py:resolve_object` |
| `doc` | the document of the piece, or none | another document than that of the piece | `make_profile_pattern` |
| `edge` | (object or name, `"EdgeN"`); a path such as `"Box.Edge3"` into a Part or link | an edge that does not exist, an object without a shape yet | `resolve_object`, `_utils.py:check_subelement` |
| `faces` | (object or name, `"FaceN"`) for each | the same as `edge` | `resolve_object`, `check_subelement` |
| `mode`, `sense` | a value of `MODES`, `SENSES` | any other; the message lists the valid ones | `_utils.py:check_choice` |

The pattern always goes in the document of the piece, and the names of the edge and the faces are looked up there, not in
the active document. What is only found out at the recompute (a curved edge, faces that do not fit) leaves the pattern in
error, with a message of the [list below](#error-messages).

## Edit a pattern from the panel

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant VP as ViewProviderProfilePattern
    participant P as ProfilePatternTaskPanel
    participant D as FreeCAD document
    U->>VP: double-click
    VP->>VP: doubleClicked: setEdit(mode 0)
    alt another task dialog is open
        VP-->>U: Report view "close the active task dialog before editing a pattern"
    else
        VP->>P: ProfilePatternTaskPanel(edited=pattern)
        P->>P: _before = _values, _expressions = expressions_of(Count, Pitch)
        P->>D: openTransaction "Edit Profile Pattern"
        U->>P: Change + click, or type a value
        P->>D: _apply_to, put other pieces' offsets back, recompute
        alt OK and nothing changed
            P->>D: _discard (abort, no Undo step)
        else OK with changes
            P->>D: commitTransaction
        else Cancel
            P->>D: abortTransaction, restore expressions and _before values, offsets, recompute
        end
        P->>VP: resetEdit
    end
```

When the piece is replaced, the panel remembers the new piece's profile offsets (`_remember_offsets`) and returns the
former piece to its offsets at the next preview. A former piece that the edited pattern already placed by Between
faces before the panel opened stays where it is, with the message "The former piece stays where Between faces placed
it." (`_placed_before`).

## Recompute: place the copies

```mermaid
sequenceDiagram
    autonumber
    participant D as FreeCAD document
    participant PP as ProfilePattern.execute
    participant E as find_element
    participant PR as piece's profile
    participant L as Copies
    D->>PP: recompute
    PP->>E: _direction: edge found again where remembered
    E-->>PP: edge name (relinks Edge if renamed), direction
    PP->>PP: piece = newest_piece(Piece)
    alt Between faces
        PP->>PP: between_faces_problem, _faces, extent_along, between_faces_moves
        PP->>PP: write Gap, Spacing
        PP->>PR: move_piece: OffsetX / OffsetY (first move)
    else Count and pitch
        PP->>PP: moves = direction x step x Pitch
    end
    PP->>L: _place_copies: add (_new_copy) or remove extras
    PP->>L: LinkedObject, Placement, PID, then purgeTouched
```

The copies' placements are the piece's placement translated by the move, rotated into the piece's container
coordinates (`container_placement(piece).Rotation.inverted()`). The `PID` is the one of the piece's profile; IDs are
described in [output](../output/README.md).

## Follow a new piece (trim, cutout or drill hole made later)

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant T as Cut or hole tool
    participant O as NewestPieceObserver
    participant F as follow_newest_pieces
    participant D as FreeCAD document
    U->>T: trim / cutout / drill hole on the piece
    T->>D: new object with TrimmedBody or baseObject = piece
    D->>O: slotChangedObject(PIECE_LINKS)
    O->>O: wait(doc)
    T->>D: recompute
    D->>O: slotBeforeRecomputeDocument, or the first slotRecomputedObject
    O->>F: follow(doc)
    F->>D: copies LinkedObject = newest_piece, pattern.touch()
    alt follow raises
        O->>O: wait(doc) again, exception reported by FreeCAD
    end
    D->>D: recompute the new piece, then the pattern
```

The second signal is the one of FreeCAD 1.1.4 without the GUI: a pattern that recompute had already computed is then
computed once more at its end. `newest_piece` walks `InList` through `drill_hole.py:_builds_on`; with several ends it keeps the visible one. A piece
removed later marks the document too (`slotDeletedObject`), and the copies go back to the piece. The shared marking
rules are in [recompute and observers](../recompute-and-observers/README.md).

## Resize of the frame (lost element names)

A new size of the frame (for example a VarSet) can turn the edge or face names into `?Edge1` or give them to other
elements. At the next recompute `_direction` and `_faces` call `find_element` with the remembered record and relink
`Edge` / `Faces` to the element found there; decision table in [states](states.md#remembered-element-edge-or-face).
When nothing is there any more, the pattern fails with "… has no straight edge where its edge … was." (or the face
variant).

## Undo or Redo

`NewestPieceObserver.slotUndoDocument` / `slotRedoDocument`: `remember_all_elements(doc)`, then
`show_newest_pieces` for patterns whose copies the Undo relinked (FreeCAD may keep that piece hidden while the tree
still lists it under a copy, so it is retried with `show_when_showable`), then the base class marks the document.

## Delete

Deleting the pattern runs `ProfilePattern.unsetupObject`, which removes every copy still in the document; the piece
stays. `slotDeletedObject` drops its `_KEPT_ELEMENTS` entry.

## Error messages

Raised as `ValueError` by `ProfilePattern.execute` (object invalid, text shown by the panel), unless noted. None is
retried automatically: the next recompute after a fix clears it.

| Message | Raised in | Cause |
|---|---|---|
| `Profile Pattern: a piece and a direction edge are needed.` | `execute` | `Piece` or `Edge` empty |
| `Profile Pattern: the direction must be a straight edge.` | `edge_direction` | the edge is not a two-vertex line |
| `Profile Pattern: the limits must be planar faces.` | `face_position` | a face is not planar |
| `Profile Pattern: Between faces needs two planar faces.` | `_between_faces` | not exactly two faces |
| `Profile Pattern: {} has no straight edge where its edge {} was.` / `… no planar face where its face {} was.` | `_lost_error` | element not found after a resize |
| `Profile Pattern: {} pieces of {} mm do not fit between the faces ({} mm).` | `between_faces_moves` | gap below `−MOVE_TOLERANCE` |
| `Between faces moves the piece by the offsets of its profile, and {} has no path edge to offset from. Use Count and pitch.` | `between_faces_problem` | no attached profile (Folded Bar, free profile) |
| `{} is a bent piece: this tool does not follow its bends yet.` | `between_faces_problem`, from `profile_chain.py:chain_problem` | Between faces with a piece over several edges |
| `Between faces moves the piece by the offsets of its profile, and in the plane of its bend they would bend {} to another radius: click an edge along the axis of the bend, or use Count and pitch.` | `between_faces_problem` | a piece over one arc, and an edge not along the axis of the arc |
| `Between faces moves the piece by the offsets of its profile, across the piece: click an edge across it, not along it, or use Count and pitch.` | `between_faces_problem` | edge along the profile |
| `Between faces moves the piece by the offsets of its profile, and an expression sets {} of {}.` | `between_faces_problem` | expression on a needed offset |
| `<Label>: <status>` | panel, `error_messages.py:failures` | any invalid object after the preview recompute |
| `MaxProFrame: close the active task dialog before editing a pattern.` | `ViewProviderProfilePattern.setEdit` | Report view message, edit refused |
| `The piece '<Name>' is in the document '<Name>', not in the given document '<Name>'.` | `make_profile_pattern` | a script gives a piece of another document; nothing is made |
| `No object named or labelled '<name>' in document …`, `'<sub>' is not an edge of <object>. Valid: …`, `Unknown mode '<mode>'. Valid: …` | `_utils.py:resolve_object`, `check_subelement`, `check_choice` | a wrong argument of the factory, not translated; nothing is made |

The panel also shows its pick hints (`_piece_hint`, `_edge_hint`, `_faces_hint`, `_faces_on_piece`) as messages, not
errors. The system-wide catalog is [errors](../../operations/errors.md).
