---
title: Cuts — flows
owner: sclMAX
sources:
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/miter_geometry.py
  - freecad/maxproframe/recompute_gate.py
verified: 0e7f30c
status: current
---

# Cuts — flows

All three panels share these rules:

- **Previews are the real objects.** The preview trims live inside one open transaction. OK commits it and Cancel
  aborts it (`EndMiterTaskPanel` and `ExtendCutTaskPanel` docstrings, `_rebuild_preview`, `_abort_preview`).
- **A failed recompute does not raise.** The panels read each trim's status with
  `create_end_miter_tool.py:_failures` (`"<Label>: <getStatusString()>"`), discard the whole preview, and show the
  reason.
- **Work waits while the panel recomputes.** Clicks, previews, highlights and dialog buttons that arrive during the
  panel's own recompute wait on `RecomputeGate` (`wait`, `defer`, `hold`) and run once the recompute ends. See
  [recompute and observers](../recompute-and-observers/README.md).
- **Changes are debounced.** Gap typing and clicks restart a 250 ms single-shot timer (`GAP_DELAY_MS`) before the
  preview updates.
- **The preview can be paused.** With "Update automatically" unchecked, the status reads "Pending changes", and OK
  still applies the current values (`accept`: `_update_preview(force=True)`).

Error texts are collected in [errors](../../operations/errors.md); the states referenced below are in
[states](states.md).

## End Miter: create

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as CreateEndMiterCommand
    participant P as EndMiterTaskPanel
    participant D as Document
    participant T as TrimmedProfile
    U->>C: Miter Ends (M, M)
    C->>P: EndMiterTaskPanel(preselected pieces)
    C->>P: showDialog and Selection.addObserver
    loop each click on a profile, trim or Folded Bar tube
        U->>P: addSelection
        P->>P: add_member, _plan (analysis, find_joints, markers)
        P->>P: singleShot(0) _after_selection
    end
    P->>D: openTransaction "Make End Miter Profile" (first preview only)
    P->>D: make_end_miter_profile per planned member, or update its boundary, Extend, Gap
    P->>D: recompute
    D->>T: execute, _end_miter (miter_planes, extension, removal_volume)
    alt a miter is invalid or an exception is raised
        P->>D: abortTransaction and remove leftover previews
        P-->>U: message "Label: reason"
    else all valid
        P-->>U: status "Preview updated"
    end
    alt OK
        U->>P: accept
        P->>P: _update_preview(force=True), then _failures again
        alt still an error
            P->>D: _discard_preview
            P-->>U: panel stays open with the error
        else valid
            P->>D: commitTransaction
            P-->>U: panel closes, selection cleared
        end
    else Cancel, or FreeCAD closes the dialog
        U->>P: reject or closed
        P->>D: abortTransaction, restore member visibility
    end
```

What the panel tells the user before any recompute (`EndMiterTaskPanel._plan`):

- With fewer than two members: "Select two or more profiles to miter."
- Corners where three or more profiles meet are skipped and drawn as red markers (`miter_joints.py:find_joints`,
  `SKIPPED`): "Skipped (x, y, z): three or more profiles meet here and are not mitered (names)."
- A member whose path cannot be measured is listed as "Label: error" (`analysis`).

Geometry failures raised during `execute`, as `miter_geometry.py:MiterError`:

- "End Miter: profiles overlap in the same direction." (`miter_plane`)
- "End Miter: the joint is too far to extend the profile (… mm, limit … mm)." (`MiterPlane.extension`; the limit
  is `EXTENSION_LIMIT` = 10 section diagonals)
- "End Miter: the profile section is not a closed face and cannot be extended." (`MiterPlane.extension`)
- "End Miter: the profile does not cross its own path." (`_section`)

When nothing is cut, the trim keeps the body and the console warns "{Label}: no trimming face cuts the profile, it
is left uncut." (`TrimmedProfile.makeShape`).

When a preview is dropped from a Folded Bar, `release_piece` hands the bar its tube back first, and the document is
recomputed again (`_drop_preview`, `_abort_preview`). See [folded bars](../folded-bars/README.md).

## End Miter: edit

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewProviderTrimmedProfile
    participant P as EndMiterTaskPanel
    participant D as Document
    U->>V: double-click the miter
    V->>P: setEdit, EndMiterTaskPanel(edited)
    P-->>U: "Extend and Gap apply to (miter and partner miters)"
    U->>P: OK with Extend and Gap
    P->>D: openTransaction "Edit End Miter"
    P->>D: MiterExtend and MiterGap on miters_to_edit, then recompute
    alt a miter is invalid
        P->>D: abortTransaction and recompute
        P-->>U: panel stays open with the error
    else valid
        P->>D: commitTransaction, resetEdit
    end
```

The edit panel has no preview. Cancel changes nothing because nothing was written before OK (`reject`).
`miters_to_edit` adds every End Miter whose body is a partner of the edited miter and whose boundary points back at
it, so both sides of a joint keep the same gap.

## Extend / Cut: create, with Apply and continue

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant P as ExtendCutTaskPanel
    participant D as Document
    participant T as TrimmedProfile
    U->>P: first click: target face, or profile in the tree
    P->>P: _set_target (checks)
    alt target refused
        P-->>U: problem message, no target
    end
    loop each further click
        U->>P: addSelection, _add_profile (checks), Ctrl+click drops one
    end
    P->>P: _changed, preview timer 250 ms
    P->>D: openTransaction "Make Extend Cut" (first preview only)
    P->>D: make_extend_cut_profile per profile, KeepEnd
    P->>D: recompute
    D->>T: execute, _extend_cut (extend_cut_plane, target_face)
    alt a trim is invalid
        P->>D: abortTransaction, remove previews
        P-->>U: reason
    else valid
        P->>P: _cut_off_pieces, draw them in red
    end
    alt Apply and continue
        U->>P: apply_and_continue
        P->>D: commitTransaction (own Undo step)
        P->>P: profiles become the new trims, target cleared, KeepEnd back to Auto
        U->>P: click the target of the other end, then repeat from the preview
    else OK
        U->>P: accept
        P->>D: commitTransaction
    else OK after Apply with no new target
        P->>D: discard the empty preview, close without Undo step
    else Cancel
        P->>D: abortTransaction (only the work since the last Apply)
    end
```

The panel refuses a target or profile before anything is built, with these messages
(`create_extend_cut_tool.py:_target_faces`, `_set_target`, `_add_profile`):

| Check | Message | Code |
|---|---|---|
| target is a sketch face | "{}: a sketch cannot be the target" | `_target_faces` |
| picked element is not a face | "{}: {} is not a face" | `_target_faces` |
| picked face is not flat | "{}: {} is not a planar face" | `_target_faces`, `is_flat_face` |
| target and profile are one chain, or a Folded Bar folds it | "{} cannot trim itself" | `_related`, `_folds` |
| profile and target meet at a folded corner | "{} cannot be cut at its folded corner with {}." | `fold_problem` |
| profile already has this joint against this target | "{} is already cut against this target" | `_already_cut` |
| target face runs along the profile axis | "{} runs parallel to the target: it cannot reach it" | `parallel_problem` |
| no target yet at OK | "Select the target face or profile." | `texts()["missing_target"]` |
| whole Folded Bar picked as target | text of `folded_bar_ends.whole_bar_target_message` | `_picks` |

Recompute failures (`MiterError` in `trimmed_profile.py`):

- "Extend / Cut: the target plane is parallel to the profile axis." (`_extend_cut_side`)
- "Extend / Cut: the profile axis crosses no face of {}." (whole target, `_crossed_face`)
- "Extend / Cut: the target face {} of {} is not planar." (lost face, see [states](states.md#extend-cut-target-face))
- "Extend / Cut: the joint is too far to extend the profile (…)." (`MiterPlane.extension`)

Change target arms the next click as the new target (`_on_change_target_toggled`). Flip side changes KeepEnd
([states](states.md#keepend)); when the previews are missing it first forces them, because the Auto piece comes from
the trims (`_flip`).

## Extend / Cut and Notch: edit

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewProviderTrimmedProfile
    participant P as ExtendCutTaskPanel or NotchTaskPanel
    participant D as Document
    U->>V: double-click the trim
    V->>P: setEdit, panel(edited), show_panel
    P->>D: openTransaction "Edit Extend Cut" or "Edit Notch"
    P->>P: remember values and Gap expression (_edit_before)
    loop each change (click sets the target, Gap, Flip side)
        P->>D: _preview_edit: _retarget the edited trim, recompute
        P-->>U: discarded piece in red, or the error
    end
    alt OK
        P->>D: _retarget and recompute
        alt invalid
            P->>D: _restore_edit (abort, put values back, recompute)
            P->>D: openTransaction again
            P-->>U: panel stays open, changes pending
        else nothing changed in the end
            P->>D: abortTransaction and recompute, no Undo step
        else changed
            P->>D: commitTransaction
        end
    else Cancel, or dialog closed
        P->>D: _restore_edit, the trim as it was
    end
```

`_put_back_edit` covers undo being disabled: it rewrites `TrimmingBoundary`, `TrimGap` and `KeepEnd`, and restores
expressions first. When the trim was deleted while the panel was open, it leaves the document alone, because aborting
there would bring the trim back and recomputing would crash FreeCAD.

## Notch: create

The Notch reuses the Extend / Cut panel (`NotchTaskPanel(ExtendCutTaskPanel)`), with these differences:

- The target is a whole profile. A click on any face or edge picks the whole profile (`_target_faces` returns no
  face, `face_target = False`).
- "Update automatically" is off by default (`auto_preview_default = False`, parameter `Notch Auto Preview`), so OK
  builds the notches on demand (`accept`: `_update_preview(force=True)`).
- The transaction is "Make Notch", and the factory is `make_notch_profile`.

```mermaid
sequenceDiagram
    autonumber
    participant D as Document
    participant T as TrimmedProfile (Notch)
    participant O as FreeCAD Part / OCC
    D->>T: execute, _notch
    T->>T: _notch_kept_start (KeepEnd if the target crosses, else far end)
    T->>T: _notch_cutter (TrimGap)
    alt TrimGap is 0
        T->>T: cutter is the target shape
    else straight profile target
        T->>O: grow the section by the gap, extrude along the axis (_grown_profile)
    else other target
        T->>O: makeOffsetShape with tolerance 1e-6, then 1e-3
        alt no solid
            T-->>D: MiterError "Notch: the gap of N mm cannot be applied to Label."
        end
    end
    T->>O: BOPTools slice body with cutter
    T->>T: keep the piece nearest the far end section, cut the others
    T->>D: Shape, structure data (CuttingAngle "P")
```

## Part moved

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant G as App::Part (container)
    participant O as TrimPlacementObserver
    participant T as Trim
    participant D as Document
    U->>G: change Placement
    G->>O: slotChangedObject(Placement)
    alt document restoring, or not a container
        O-->>G: ignore
    else
        O->>O: trims_moved_by (body and target in different containers)
        O->>T: touch, when the moves differ from the last recompute
        U->>D: next recompute moves the cut
    end
```

A trim cannot link the Parts that hold its body and target: the trim lives in the Part of its body, so such a link
would form a cycle (`TrimPlacementObserver` docstring). The observer is installed on first use of a trim
(`trimmed_profile.py:ensure_observer`). Its lifecycle is described in
[recompute and observers](../recompute-and-observers/README.md).
