---
title: Joints — flows
owner: sclMAX
sources:
  - freecad/maxproframe/create_interlock_tool.py
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/tab_interlock.py
  - freecad/maxproframe/miter_finger_interlock.py
  - freecad/maxproframe/interlock_highlight.py
  - freecad/maxproframe/interlock_geometry.py
  - freecad/maxproframe/tab_geometry.py
  - freecad/maxproframe/miter_finger_geometry.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/_utils.py
verified: 5027b899
status: current
---

# Joints — flows

Every Interlock flow follows these rules:

- **The Interlock made is the preview.** The panel opens `Create Interlock` (or `Edit Interlock`) and keeps the object
  in that transaction. OK and Apply and continue commit it, and Cancel aborts it (`InterlockTaskPanel._open_transaction`,
  `accept`, `apply_and_continue`, `_discard`).
- **Nothing recomputes inside an observer callback.** Clicks are queued and taken with `QTimer.singleShot(0)`
  (`addSelection`, `_take_clicks`). While any document recomputes, clicks, field changes and the overlay wait
  `GAP_DELAY_MS` (250 ms, `create_end_miter_tool.py`) and try again (`_busy`, `_retry`, `_overlay_later`). The panel
  uses its own `_recomputing` flag, not `RecomputeGate`. See
  [recompute and observers](../recompute-and-observers/README.md).
- **Refusals are messages, not exceptions.** `InterlockError` texts and the status of an invalid bar or piece show in
  the panel's message label, in its first group, and OK stays disabled (`problems`, `_show`). Of several objects in
  error the label shows the first one, as its status string, without its label (`_invalid`). It is not coloured nor
  scrolled into sight: this panel uses no helper of `error_messages.py`. With no panel open, FreeCAD itself notifies
  the pieces a recompute leaves in error (`error_messages.py` module docstring). The texts are listed in
  [errors](../../operations/errors.md).

States referenced below are in [states](states.md).

## Pick two faces and work out the kind

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as InterlockCommand
    participant P as InterlockTaskPanel
    participant M as miter_finger_interlock
    participant T as tab_interlock
    U->>C: Interlock (with or without preselected faces)
    C->>P: InterlockTaskPanel(picks), showDialog, Selection.addObserver
    loop each click until an Interlock is made
        U->>P: addSelection (queued, singleShot 0)
        P->>P: clicked_face (refuse no face or a bend of a bar)
        P->>P: picked_face (inner wall of a folded corner?)
        P->>M: end_mitered (hint only)
    end
    P->>P: _deduce(first, second)
    alt either clicked piece is bent
        P-->>U: "... is a bent piece: this tool does not follow its bends yet.", OK disabled
    else both inner walls of one folded corner, corner free
        P->>P: kind Fingers, (bar, piece_a, piece_b)
    else miter_order(first, second) has no error
        P->>M: miter_order
        P->>P: kind Fingers, MiterOrder
    else miter_order.found (a miter corner refused)
        P-->>U: miter refusal, OK disabled
    else tab_order(first, second) has no error
        P->>T: tab_order (clicked order, then reversed)
        P->>P: kind Tabs, TabOrder
    else no T joint found
        P-->>U: Fingers refusal, or unmitered_corner refusal, or Tabs refusal
    end
```

When the pair is refused, the refusal shown is chosen in this order (`_deduce`):

1. The bent-piece refusal (`profile_chain.bent_problem`), of the first face clicked, then of the second. It comes with
   the second click: a bent piece clicked first is taken, and the panel asks for the other face (`clicked_face`).
2. The miter refusal, when either tube has an End Miter against the other (S7 in the code docstring).
3. The refusal of the Tabs order whose crossbar does end on the rail face (`TabOrder.found`).
4. The Fingers refusal, when both faces are on one Folded Bar, or one is on a bar and the other on no tube
   (`_fingers_meant`).
5. The `unmitered_corner` message for two tubes whose ends meet without End Miters.
6. The refusal of the Tabs order as clicked.

## Create Fingers at a folded corner

```mermaid
sequenceDiagram
    autonumber
    participant P as InterlockTaskPanel
    participant D as Document
    participant I as Interlock
    participant B as FoldedBar
    participant G as unfolded_geometry
    P->>P: _fingers_corner (picked_corner, no Interlock with the same key)
    P->>D: openTransaction "Create Interlock"
    P->>I: make_interlock(bar, piece_a, piece_b, field values)
    I->>B: bar.Interlocks += Interlock
    P->>D: recompute
    D->>B: execute, bar_settings, corner_interlocks
    B->>G: unfold with FingerSettings at that corner
    alt fingers or step depth refused
        G-->>B: InterlockError as UnfoldError
        B-->>P: bar Invalid, getStatusString
        P-->>P: message, OK disabled, Interlock kept in the transaction
    else fit
        B-->>P: folded bar with fingers
        P->>P: overlay drawn, OK enabled
    end
```

`make_interlock` does not check the settings. The bar's recompute does (`folded_bar.corner_interlocks`,
`unfolded_geometry._bends`: `FingerSettings.check`, `check_step`, `check_step_fit`). An Interlock on no folded corner
of the bar, or a second one on a corner, puts the bar in error naming them (`corner_interlocks`).

## Create Fingers at an End Miter corner

```mermaid
sequenceDiagram
    autonumber
    participant P as InterlockTaskPanel
    participant D as Document
    participant M as miter_finger_interlock
    participant F as FingerPiece (A and B)
    participant G as miter_finger_geometry
    P->>D: openTransaction "Create Interlock"
    P->>M: make_miter_fingers(first, second, settings)
    M->>M: _located (straight tubes, newest piece, flat face, snapshots)
    M->>M: _check (twin, bar ends, both End Miters, equal gaps, fit)
    alt InterlockError
        M-->>P: raise
        P->>D: abortTransaction
        P-->>P: keep the last face, show the refusal
    else ok
        M->>D: Interlock (Kind Fingers, AtEndMiter, FaceA, FaceB)
        M->>D: _make_piece FingersA _Fg, FingersB _Fg
        P->>D: recompute
        D->>F: execute, interlock_fingers
        F->>G: make_fingers(FingerSettings, MiterCorner)
        G-->>F: TubeFingers, joined (fuse own fingers, cut the other's)
        F-->>P: Length to the finger tips
    end
```

The face clicked first is tube A, which owns the first finger (`miter_order`, D3 in the code). On a Folded Bar the
click stands for the tube under it (`tab_interlock._on_bar`, `folded_bar.segment_at`). The new `_Fg` piece becomes
the newest piece of that tube, and the bar folds it on the next recompute (`folded_bar.follow_new_pieces`). After
creation, the same checks run again at every recompute of either piece (`_corner`). If one fails, that piece goes to
the Refused state.

## Create Tabs at a T joint

```mermaid
sequenceDiagram
    autonumber
    participant P as InterlockTaskPanel
    participant D as Document
    participant T as tab_interlock
    participant Tb as TabPiece _Tb
    participant Sl as SlotPiece _Sl
    participant G as tab_geometry
    P->>D: openTransaction "Create Interlock"
    P->>T: make_tab_interlock(crossbar, rail, points, settings)
    T->>T: _located (straight tubes), _check (twin, _joint, _check_bar_end, tab_geometry.check)
    alt InterlockError
        T-->>P: raise
        P->>D: abortTransaction, show the refusal
    else ok
        T->>D: Interlock (Kind Tabs, CrossbarFace, RailFace, snapshots)
        T->>D: _make_piece TabPiece on the crossbar, SlotPiece on the rail
        P->>D: recompute
        D->>Tb: execute, interlock_shapes
        Tb->>G: make_tabs(TabSettings, TJoint)
        G-->>Tb: tabs fused, Length to the tab tips
        D->>Sl: execute, interlock_shapes
        G-->>Sl: slots cut from the rail piece
    end
```

The crossbar end is the Extend Cut against the rail in the crossbar's stack, including its gap. Without one, it is
the crossbar's end face nearest the rail face (`tab_interlock._end_plane`). The two pieces do not depend on each
other: each reads the Interlock (`tab_interlock.py` docstring).

## Checks of the make_ functions

The three factories need no GUI, open no transaction and do not recompute. How to call them is in
[scripting](../../scripting.md#folded-bars-and-interlocks). `InterlockError` is a `ValueError`
(`interlock_geometry.py:InterlockError`).

| Check | `interlock.py:make_interlock` | `tab_interlock.py:make_tab_interlock`, `miter_finger_interlock.py:make_miter_fingers` |
|---|---|---|
| Each object exists, given as an object, its Name or its unique Label (`_utils.py:resolve_object`) | `ValueError` | `ValueError` |
| Names of the settings | `ValueError` for a name that is no property of the Interlock (`_check_values`) | `ValueError` for a name not in `TAB_PROPERTIES` or `FINGER_PROPERTIES` (`_unknown_settings`) |
| Values of the settings | `ValueError` only for `Kind` and `Tip` (`_utils.py:check_choice`) | an unknown `Tip` is a `ValueError`; values that do not fit are an `InterlockError` (`FingerSettings.check`, `TabSettings.check`) |
| The bar is a Folded Bar: "{} is not a Folded Bar." | `ValueError` | no bar argument; a piece may be a bar, and its face stands for the tube under the point (`_on_bar`) |
| The sub-element exists on the piece (`_utils.py:check_subelement`) | no sub-element | `ValueError` with the valid range. An edge or a vertex exists: on a tube it gets the `InterlockError` of a face that is not flat, on a Folded Bar it stands for the face under its point |
| Straight tubes | not checked | `InterlockError` (`refuse_bent_tubes`) |
| The joint | not checked | `InterlockError`, as in the panel: twin, bar ends, End Miters, fit (`_check`) |

What stays in the document after a refusal:

- `make_tab_interlock` and `make_miter_fingers` make all these checks before they add anything, so nothing stays.
- `make_interlock` adds the Interlock first, because its values are checked against its properties, and removes it when
  `_check_values` refuses them. Nothing stays either.
- What `make_interlock` does not check shows at the recompute: two pieces that meet at no folded corner of the bar, a
  second Interlock on a corner, or fingers that do not fit put the bar in error (`folded_bar.py:corner_interlocks`).
  The Interlock stays in the bar's `Interlocks`.
- With `Kind="Tabs"`, `make_interlock` makes an Interlock with no faces and no pieces. The bar leaves it out
  (`interlock.py:on_folded_corner`) and reports nothing.
  > Inferred: a value of the wrong type (`Count="x"`) passes `_check_values` and fails in the later `setattr`, which is
  > outside the `try`, so the Interlock would stay in the document, in no bar.

## Change settings, or edit an existing Interlock

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewProviderInterlock
    participant P as InterlockTaskPanel
    participant D as Document
    U->>V: double-click the Interlock or a _Tb, _Sl, _Fg piece
    alt another task dialog is open
        V-->>U: console message, no edit
    else
        V->>P: EDIT_PANEL(obj), edited = obj
        P->>D: openTransaction "Edit Interlock"
    end
    U->>P: change Count, width, tip, depth, length, clearance or Flip
    alt a document is recomputing
        P->>P: singleShot GAP_DELAY_MS, _retry
    else
        P->>D: set changed properties, recompute
        P->>P: _invalid (bar, or pieces and their bars)
        P-->>U: message and overlay updated
    end
    alt OK with changes
        P->>D: remember_values, commitTransaction
    else OK unchanged
        P->>D: _discard (no Undo step)
    else Cancel
        P->>D: abortTransaction, or restore values by hand
    end
```

The same `_changed` → `_apply` path runs while creating, once the Interlock is made. An edit panel takes no clicks:
`addSelection` returns while `edited` is set.

## Keep: OK and Apply and continue

- **OK** (`accept`): applies a pending value and refuses while `problems()` is not empty. Then it remembers the
  values for the next Interlock of that kind (`remember_values`, see [config](../../operations/config.md)), commits,
  closes and clears the selection. If Apply and continue already kept the last Interlock, OK only closes.
- **Apply and continue** (`apply_and_continue`): creating only. It does what OK does, then resets `obj`, `bar` and
  `faces` and keeps the panel open with the same settings. The next transaction opens with the next pair's second
  face (`_make`).
- **Cancel** (`reject`): refused while the panel's own recompute runs. Otherwise it aborts the transaction
  (`_discard`), which removes only the Interlock made since the last Apply and continue.

## Delete an Interlock or a bar

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant D as Document
    participant I as Interlock
    participant Pc as Interlock piece
    participant U2 as Objects built on the piece
    U->>D: delete the Interlock
    D->>I: unsetupObject (not by undo)
    I->>D: removeObject each piece (interlock_pieces)
    D->>Pc: unsetupObject, give_back
    Pc->>Pc: folded_bar.release_piece
    Pc->>U2: relink to the piece under it (same faces, edges, vertices)
    Pc->>D: show the piece under it unless something is built on it
```

Deleting a Folded Bar runs `FoldedBar.unsetupObject`, which removes the Interlocks no other bar lists
(`folded_bar.remove_interlocks`). Undo brings everything back (`tab_interlock.py` docstring).

## Piece recompute after an upstream change

```mermaid
sequenceDiagram
    autonumber
    participant D as Document
    participant Pc as Interlock piece
    participant I as Interlock
    participant Un as Piece under it
    D->>Pc: execute
    Pc->>Un: hide it and the pieces under it
    Pc->>Pc: _detach_faces (unname linked faces)
    Pc->>I: made: refuse_bent_tubes, then tab_faces or interlock_faces
    I->>Un: found_face on the remembered plane
    alt tubes straight, face found and checks pass
        Pc->>Pc: Shape = joined or fused or cut
    else tube bent, face lost or check fails
        Pc->>Pc: Shape = shape under it
        Pc-->>D: InterlockError, piece in error
    end
    Pc->>Pc: _name_faces (link the faces of the new shape)
```

The pieces under are hidden also without the GUI (`_utils.py:hide`). A tube whose path is bent after the Interlock was
made gives the bent-piece message, and the piece keeps the shape under it. A face lost gives "The interlock … lost the
face of … it was made on." (`tab_faces`, `interlock_faces`).

## Highlight from the tree selection

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant S as TreeSelection
    participant O as InterlockOverlay
    participant V as 3D view scene graph
    U->>S: select an Interlock (tree or 3D view)
    S->>S: later(0), single-shot QTimer
    S->>S: refresh
    alt a document is recomputing
        S->>S: later(GAP_DELAY_MS)
    else exactly one Interlock selected, no Interlock panel shown
        S->>O: show(obj), drawing(obj)
        O->>V: add SoAnnotation (orange first faces, blue second, mark)
    else anything else
        S->>O: remove
    end
```

Orange is the inner wall of the tube that owns the first finger, swapped by Flip, or the rail face for Tabs. Blue is
the other face. The mark is the point of the line where the planes of the two largest faces meet that is nearest
a reference point: midway between the two sides' centers for Fingers, or the center of the crossbar wall for Tabs
(`interlock_highlight.drawing`, `meeting_point`). Recompute, delete, undo and redo events also trigger a refresh, so a
property changed in the editor shows without selecting the Interlock again (`TreeSelection` docstring).
