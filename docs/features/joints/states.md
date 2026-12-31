---
title: Joints — states
owner: sclMAX
sources:
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/interlock_geometry.py
  - freecad/maxproframe/create_interlock_tool.py
  - freecad/maxproframe/tab_interlock.py
  - freecad/maxproframe/tab_geometry.py
  - freecad/maxproframe/miter_finger_interlock.py
  - freecad/maxproframe/interlock_highlight.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/profile_chain.py
verified: 5027b899
status: current
---

# Joints — states

An Interlock has one stored enumeration, `Kind`, plus the `AtEndMiter` marker. Together they give its variant (see
[data](data.md)). `Tip` is also an enumeration (`Square`, `Chamfer`, `Round`), but it has no lifecycle: any value can
follow any other, and only `TipSize` depends on it. The other lifecycles covered here belong to the panel, the
pieces and the highlight. None of them is saved.

## Interlock variant (Kind and AtEndMiter)

```mermaid
stateDiagram-v2
    state "Fingers, no marker (folded corner)" as Folded
    state "Fingers, AtEndMiter (miter corner)" as Miter
    state "Tabs (T joint)" as Tabs
    [*] --> Folded: Interlock.__init__ sets Kind = Fingers
    Folded --> Folded: make_interlock
    Folded --> Miter: make_miter_fingers, add_miter_properties
    Folded --> Tabs: make_tab_interlock sets Kind = Tabs
    Folded --> Tabs: property editor (unguarded)
    Tabs --> Folded: property editor (unguarded)
    Folded --> [*]: deleted, or its bar deleted
    Miter --> [*]: deleted, pieces removed
    Tabs --> [*]: deleted, pieces removed
```

Each factory creates the object as Fingers and sets its final variant before it returns. No recompute runs in
between. A script that calls a factory makes the same transitions, with the checks listed in
[flows](flows.md#checks-of-the-make_-functions).

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Fingers, no marker | object created | `Kind` not yet present | `interlock.py:Interlock.add_properties` |
| Fingers | Fingers at a folded corner | panel picks two inner walls of one folded corner | the corner exists and has no Interlock (`_fingers_corner`) | `interlock.py:make_interlock` |
| Fingers | Miter corner | panel picks two inner walls of an End Miter corner | `miter_order` finds no error: straight tubes, both End Miters, equal gaps, free bar ends, no twin, the fingers fit | `miter_finger_interlock.py:make_miter_fingers` |
| Fingers | Tabs | panel picks a crossbar wall and a rail face | `tab_order` finds no error: straight tubes, a T joint, free bar end, no twin, the tabs fit | `tab_interlock.py:make_tab_interlock` |
| Tabs ↔ Fingers | each other | user edits `Kind` in the property editor | none; only `show_kind_properties` runs | `Interlock.onChanged` |
| Miter corner | — | `Kind` edited | blocked in the editor: `Kind` is read-only | `interlock.py:add_miter_properties` |
| any | removed | user deletes the Interlock (not by undo) | — | `Interlock.unsetupObject` removes the pieces |
| Fingers at a folded corner | removed | its bar is deleted | no other bar lists it | `folded_bar.py:remove_interlocks` |
| any | same, upgraded | document opened | — | `Interlock.onDocumentRestored`: missing properties added, the `Kind` list reset, `Touched` preserved |

## Interlock panel

```mermaid
stateDiagram-v2
    state "No face" as NoFace
    state "One face" as OneFace
    state "Made, transaction open" as Made
    state "Editing, transaction open" as Editing
    state "Kept" as Kept
    state "Discarded" as Discarded
    [*] --> NoFace: InterlockCommand.Activated
    [*] --> Editing: double-click, EDIT_PANEL
    NoFace --> OneFace: clicked_face accepted
    NoFace --> NoFace: no face or a bend, refused
    OneFace --> OneFace: pair refused, or the same tube again
    OneFace --> Made: _deduce finds a kind, _make
    Made --> OneFace: factory raises InterlockError, transaction aborted
    Made --> Made: field changed, _apply and recompute
    Made --> NoFace: Apply and continue, commit
    Made --> Kept: OK, no problems
    NoFace --> Kept: OK after Apply and continue
    Editing --> Editing: field changed, _apply and recompute
    Editing --> Kept: OK with changes, commit
    Editing --> Discarded: OK unchanged, or Cancel
    Made --> Discarded: Cancel or dialog closed
    NoFace --> Discarded: Cancel
    OneFace --> Discarded: Cancel
    Kept --> [*]
    Discarded --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| No face / One face | One face | click, or a preselected face | not a click on no face or on a bend of a bar (`clicked_face`) | `InterlockTaskPanel._pick` |
| One face | One face | second click refused | `_deduce` returns a refusal, a bent piece first (`profile_chain.bent_problem`). The newest face starts the next pair, unless only the first face is a folded-corner inner wall. | `_pick` |
| One face | Made | second click makes a kind | `_deduce`: folded corner, then miter corner, then Tabs | `_pick`, `_make` (`openTransaction "Create Interlock"`) |
| Made | One face | `make_miter_fingers` or `make_tab_interlock` raises | `InterlockError` | `_make`: `abortTransaction`, keeps the last face |
| Made / Editing | same | field changed | waits `GAP_DELAY_MS` (250 ms) while any document recomputes | `_changed`, `_apply`, `_retry` |
| Made | No face | Apply and continue | creating only, not recomputing, `problems()` empty | `apply_and_continue`: `remember_values`, `commitTransaction` |
| Made | Kept | OK | not recomputing, `problems()` empty | `accept`: `remember_values`, `commitTransaction` |
| No face | Kept | OK | an Interlock was kept with Apply and continue and none made since | `accept`, `_nothing_since_applied` |
| Editing | Kept / Discarded | OK | changed: commit. Unchanged: `_discard`, so no Undo step. | `accept` |
| any | Discarded | Cancel, or FreeCAD closes the dialog | not recomputing (Cancel) | `reject`, `closed`, `_form_gone`, `_discard` |

OK and Apply and continue are enabled only while `problems()` is empty (`_enable_ok`, `can_accept`, `can_apply`).
`problems()` holds the faces still to pick, the last refusal, or the status string of an invalid bar or piece
(`_invalid`). If undo is disabled and aborting does not restore the document, `_discard` removes the new Interlock or
writes back the values it had before editing.

## Interlock piece (`_Tb`, `_Sl`, `_Fg`)

```mermaid
stateDiagram-v2
    state "Shaped (tabs, slots or fingers)" as Shaped
    state "Refused (shape under it, in error)" as Refused
    [*] --> Shaped: execute, made() succeeds
    [*] --> Refused: execute, made() raises
    Shaped --> Refused: recompute, a face lost or a check fails
    Refused --> Shaped: recompute, the cause fixed
    Shaped --> [*]: removed, give_back
    Refused --> [*]: removed, give_back
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| any | Shaped | recompute | `made(fp)` returns the joint shapes | `tab_interlock._InterlockPiece.execute`; `TabPiece.shaped`, `SlotPiece.shaped`, `FingerPiece.shaped` |
| any | Refused | recompute | `made` raises (a tube that is now bent: `refuse_bent_tubes`; lost face: `tab_faces` or `interlock_faces`; `_check_bar_end`, `_check_bar_ends`, `_miters`, `_check_gaps`, the geometry checks). The `finally` block keeps `_uncut_shape(under.Shape)`. | `_InterlockPiece.execute` |
| any | removed | the piece or its Interlock is deleted (not by undo) | the piece under it is still alive | `_InterlockPiece.unsetupObject`, `give_back` |

> Inferred: the exception leaves `execute`, so FreeCAD marks the piece invalid with the message. The panel reads that
> state through `"Invalid" in obj.State` and `getStatusString()` (`InterlockTaskPanel._invalid`).

A folded-corner Interlock has no piece. Its refusals put the bar in error instead (`UnfoldError` from
`folded_bar.corner_interlocks` or `unfolded_geometry._bends`). See [folded bars](../folded-bars/README.md).

## Highlight (tree selection)

```mermaid
stateDiagram-v2
    state "Not installed" as Off
    state "No overlay" as Idle
    state "Refresh pending" as Pending
    state "Overlay drawn" as Drawn
    [*] --> Off
    Off --> Pending: ensure_tree_selection (first Interlock attached or panel opened)
    Idle --> Pending: selection, recompute, delete, undo or redo event
    Drawn --> Pending: same events
    Pending --> Pending: a document recomputing, retry in GAP_DELAY_MS
    Pending --> Drawn: exactly one Interlock selected, no Interlock panel shown
    Pending --> Idle: otherwise
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| Not installed | Pending | `ViewProviderInterlock.attach` or `panel_opened` | first use | `interlock_highlight.ensure_tree_selection` (`observers.ensure`, key `interlock_highlight.TreeSelection`) |
| any installed | Pending | `addSelection`, `removeSelection`, `setSelection`, `clearSelection`, `slotRecomputedDocument`, `slotDeletedObject`, `slotDeletedDocument`, `slotUndoDocument`, `slotRedoDocument` | an earlier refresh is not already due | `TreeSelection.later` (one single-shot `QTimer`) |
| Pending | Drawn | timer fires | no document recomputing, `selected_interlock()` not None, `_panel_open()` False, `drawing(obj)` not None | `TreeSelection.refresh`, `InterlockOverlay.show` |
| Pending | No overlay | timer fires | otherwise | `InterlockOverlay.remove` |

Each open panel draws its own overlay for the Interlock it makes or edits (`InterlockTaskPanel._draw_overlay`).
`drawing` returns None, and nothing is drawn, when a face is lost or the bar is in error. It catches every exception
(`interlock_highlight.drawing`).

## Findings

- **`Kind` is editable on Tabs and folded-corner Interlocks.** Only `add_miter_properties` makes it read-only. The
  panel disables its kind combo with the comment "The two faces make the kind: it shows, it is no choice"
  (`create_interlock_tool.py:_build_form`).
  > Inferred: Tabs → Fingers in the property editor makes the `_Tb` and `_Sl` pieces build `make_tabs` with a
  > `FingerSettings`, which has no `tab_length` (`tab_geometry._Layout.__init__`). They would fail with an
  > `AttributeError` instead of an `InterlockError` message. Fingers → Tabs on a folded-corner Interlock makes
  > `corner_interlocks` skip it (`on_folded_corner` False), so the bar unfolds without fingers and reports no error.
- **The panel allows a Count of 1 for Fingers** (`count_field(1, MAX_COUNT, …)`), but `FingerSettings.check` refuses
  fewer than 2. The refusal shows in the panel, so this is a message path, not a silent state.
