---
title: Cuts — flows
owner: sclMAX
sources:
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/miter_geometry.py
  - freecad/maxproframe/miter_joints.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/recompute_gate.py
  - freecad/maxproframe/_utils.py
verified: a65d5221
status: current
---

# Cuts — flows

All three panels share these rules:

- **Previews are the real objects.** The preview trims live inside one open transaction. OK commits it and Cancel
  aborts it (`EndMiterTaskPanel` and `ExtendCutTaskPanel` docstrings, `_rebuild_preview`, `_abort_preview`).
- **A failed recompute does not raise.** The panels read each trim's status with
  `error_messages.py:failures` (`"<Label>: <getStatusString()>"`, the label once when the status already starts with
  it), discard the whole preview, and show the reason.
- **Work waits while the panel recomputes.** Clicks, previews, highlights and dialog buttons that arrive during the
  panel's own recompute wait on `RecomputeGate` (`wait`, `defer`, `hold`) and run once the recompute ends. See
  [recompute and observers](../recompute-and-observers/README.md).
- **Changes are debounced.** Gap typing and clicks restart a 250 ms single-shot timer (`GAP_DELAY_MS`) before the
  preview updates.
- **The preview can be paused.** With "Update automatically" unchecked, the status reads "Pending changes", and OK
  still applies the current values (`accept`: `_update_preview(force=True)`).

Error texts are collected in [errors](../../operations/errors.md); the states referenced below are in
[states](states.md).

### What the panels select, show and scroll to

| Panel | In the 3D view | In the panel |
|---|---|---|
| End Miter | selects every listed member, or its preview, as a whole object (`EndMiterTaskPanel._highlight_members`); blue markers at joints, red ones at skipped points (`MARKER_COLORS`). When a new miter panel closes by OK or Cancel, nothing stays selected | the plan, the notes and the error in one label (`_show_messages`); it does not scroll |
| Extend / Cut, Notch | outlines the target in orange, the profiles or their previews in blue and the pieces cut off in red (`HIGHLIGHT_COLORS`, `ExtendCutTaskPanel._draw_highlights`); the selection is left alone | a new message scrolls into sight, and a value being typed stays in sight too (`_show_messages`, `error_messages.py:bring_into_sight`) |

When an Extend / Cut fails because the [side to keep is not clear](states.md#keepend), the panel selects the rows that
ask for it, so Flip side is ready. It does so only while no row is selected: a selection is never changed
(`_select_unclear`). A trim opened for editing shows its error at once.

One that [asks for its side again](states.md#side-asked-again) opens with its row selected and a preview of the piece OK
leaves, even with "Update automatically" unchecked (`ExtendCutTaskPanel.__init__`).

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
- While there is no corner to miter, OK is disabled, except when a miter is edited (`_enable_ok`).
- Corners where three or more profiles meet are skipped and drawn as red markers (`miter_joints.py:find_joints`,
  `SKIPPED`): "Skipped (x, y, z): three or more profiles meet here and are not mitered (names)."
- A member whose path cannot be measured is listed as "Label: error" (`analysis`), and a bent one that End Miter does not
  take with [its refusal](README.md#bent-pieces).
- A member that is mitered and whose custom section has splines gets a warning, and OK still makes its miters: "The section
  of {} has splines: its miters may come out with a wrong length. Draw the section with lines and arcs."
  (`create_end_miter_tool.py:_has_splines`).

A straight piece and a bent one, or two bent ones, may meet at two pairs of ends, as a bar that closes a U. The second
pair makes a joint only when it is as close as the closest pair, or its ends are within half the diagonal of the smaller
section (`miter_joints.py:_corners`). The partner is still one boundary (`_plan`). Of the two corners the panel miters the
one nearest a click on either piece (`EndMiterTaskPanel._chosen`), and `MiterEnd` keeps the end each miter cuts, also once
the pieces no longer meet there. Without a click (the tree) it miters both.

A corner that a Folded Bar folds, told by its place (`_fold_problem`), is refused when one of its pieces was clicked: "{}
cannot be cut at its folded corner with {}." Nothing is planned then, whatever else is listed, and OK is disabled. Without a
click it is left out while there is another corner to miter. The factory does not check it.

Geometry failures raised during `execute`, as `miter_geometry.py:MiterError`:

- "End Miter: profiles overlap in the same direction." (`miter_plane`)
- "End Miter: the joint is too far to extend the profile (… mm, limit … mm)." (`MiterPlane.extension`; the limit
  is `EXTENSION_LIMIT` = 10 section diagonals)
- "End Miter: the profile section is not a closed face and cannot be extended." (`MiterPlane.extension`)
- "End Miter: the profile does not cross its own path." (`_section`)

`make_end_miter_profile` sets `OneCut` on every new End Miter. One with `MiterExtend` on a whole straight profile cut square
at both ends extrudes the end face of the profile again, as long as its planes ask for, and cuts it once
(`TrimmedProfile._longer_body`). Any other body (a trim, a hole, a bevel), or a miter saved without `OneCut`, gets a prism
joined to each end: its faces keep their names, for what stands on them not to move.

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
    P->>D: MiterExtend, MiterGap and WholeEnds on miters_to_edit, then recompute
    alt a miter is invalid
        P->>D: abortTransaction and recompute
        P-->>U: panel stays open with the error
    else valid
        P->>D: commitTransaction, resetEdit
    end
```

The edit panel has no preview. Cancel changes nothing because nothing was written before OK (`reject`).
`miters_to_edit` adds every End Miter whose body is a partner of the edited miter and whose boundary points back at
it, so both sides of a joint keep the same gap. A Gap the user does not touch keeps its exact value: in mm the field shows
two decimals, in another unit it holds the exact value (`accept_edit`, `expression_fields.py:_LengthKeeper`).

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
    D->>T: execute, _extend_cut (auto_goes_through, extend_cut_plane, target_face)
    alt a trim is invalid
        P->>D: abortTransaction, remove previews
        P-->>U: reason, rows whose side is not clear selected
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
| target is bent, and what is picked is no flat side of a straight run | "{} is a bent piece: pick a flat face of one of its straight runs, not the whole piece, a bend or an end." | `_set_target`, `trimmed_profile.py:target_problem` |
| target or profile is bent and [not taken](README.md#bent-pieces) | "{} is a bent piece: this tool does not follow its bends yet." | `_set_target`, `_bent_body_problem` |
| picked object is no profile, as a profile to cut or a whole target | "{} is not a profile" | `_add_profile`, `piece_problem` |
| target and profile are one chain, or a Folded Bar folds it | "{} cannot trim itself" | `_related`, `_folds` |
| profile and target meet at a folded corner, but for a cut at the open corner of a closed frame of two tubes | "{} cannot be cut at its folded corner with {}." | `fold_problem`, `_cuts_open_end` |
| profile already has this joint against this target (when either is bent: twice) | "{} is already cut against this target" | `_already_cut`, `_end_taken` |
| target face runs along the profile axis (straight pieces; a bent one is judged at recompute) | "{} runs parallel to the target: it cannot reach it" | `parallel_problem` |
| no target yet at OK | "Select the target face or profile." | `texts()["missing_target"]` |
| no profiles yet at OK | "Select the profiles to extend or cut." | `texts()["missing_profiles"]` |
| whole Folded Bar picked as target | text of `folded_bar_ends.whole_bar_target_message` | `_picks` |

Recompute failures (`MiterError` in `trimmed_profile.py`):

- "Extend / Cut: the target plane is parallel to the profile axis." (`_extend_cut_side`, `_bent_cut_side`)
- "Extend / Cut: the profile axis crosses no face of {}, or enters it by a hole or a cutout. Pick the face to end on." (whole target,
  `_crossed_face`, `_check_openings`, `_check_seen`)
- The side to keep is not clear, or is asked again ([states](states.md#keepend))
- An end of a bent piece that takes no cut, or that another trim stops ([README](README.md#bent-pieces))
- "Extend / Cut: the target face {} of {} is not planar." (lost face, see [states](states.md#extend-cut-target-face))
- "{}: the face this cut ends on cannot be told since the piece changed: edit the cut and pick the face again."
  ([bent target](states.md#bent-target))
- "Extend / Cut: the joint is too far to extend the profile (…)." (`MiterPlane.extension`)

Change target arms the next click as the new target (`_on_change_target_toggled`). Flip side changes KeepEnd
([states](states.md#keepend)); when the previews are missing it first forces them, because the Auto piece comes from
the trims (`_flip`). When a side that is not clear, or an end of a bent piece that cannot be cut, leaves no preview, it
works the sides out without a trim (`_unmade_trim`).

### Which face of a whole target

With a face as the target, the cut ends on that face. With a whole profile, a straight piece ends on the flat face its
axis crosses first, seen from the end it keeps, or on Auto from the end farthest from the target
(`trimmed_profile.py:TrimmedProfile._crossed_face`); for a bent one, along the straight run being cut. The Gap goes from
that face toward the piece ([near or far face](states.md#keepend)).

- **Rounded edges.** When the axis enters by the rounded edge of a tube, the cut ends where it would if the edge were
  sharp: of the flat sides that edge rounds, the last one whose plane the axis crosses (`_face_beside_round`). An edge
  whose sides are parallel, such as the toe of a flange, does not count.
- **Openings.** A piece that would be left inside the target, because its axis goes through an opening and crosses no
  flat face, is refused (`_check_seen`). It may stay in the hollow of an open profile (`_is_open`). So is a cut, of a
  straight or a bent piece, whose axis goes through a cutout or drill hole of the target before it reaches the face found
  (`_check_openings`). Both ask to pick the face to end on (`_no_face`).

### Beveled end that is extended

An Extend / Cut or End Miter that extends a beveled end of a straight piece first cuts that end square, as far in as the
bevel goes, and extends from there (`trimmed_profile.py:TrimmedProfile._whole_end`). The slot the bevel used to leave is
filled. The body stays as it is, slot included, when:

- the trim was saved before this (no `WholeEnds`). Changing it in its panel fills the slot, unless a cutout or drill
  hole stands on the trim (`ends_whole_once_changed`): its face or corner could go with the slot;
- a trim, hole or cutout already changed that end, or the offset of that end is negative;
- the two bevels of a short piece overlap along it.

When the cut falls inside the piece, the end keeps what is left of its bevel. An end of a bent piece that is extended is
always whole (`BentMember.go_on`, `work_out_bent_miters`).

## Recompute of a cut on a bent piece

```mermaid
sequenceDiagram
    autonumber
    participant D as Document
    participant T as TrimmedProfile
    participant B as BentMember
    participant P as Profile proxy
    D->>T: execute
    T->>T: miter_problem, bent_problem on the body and targets
    alt refused piece, or Extend Cut whose side is asked again
        T-->>D: MiterError, last shape kept
    end
    opt Extend Cut to a whole target
        T->>T: _check_openings
        alt the axis enters the target by a cutout or drill hole
            T-->>D: MiterError, last shape kept
        end
    end
    T->>B: work_out_bent_miters: the planes at each end
    B->>B: check_end, go_on, check_reach
    alt end takes no cut, or an earlier trim stops it
        B-->>D: MiterError, last shape kept
    end
    T->>P: mitered(planes): straight end bars cut, then swept with the bends
    alt cut longer than the straight run
        P-->>D: ValueError, last shape kept
    end
    T->>D: Shape, BentMiters, Length, cut angles
```

`BentMiters` holds the planes of the trims under this one too, so a trim reads those of its body and never works them out
again. A body that was never recomputed is an error: "{}: its cut is not worked out yet, recompute it"
(`trimmed_profile.py:bent_miters`).

## Created from a script

`make_end_miter_profile`, `make_extend_cut_profile`, `make_notch_profile` and `make_target_joint` need no GUI. They open
no transaction and do not recompute. They raise `ValueError` before anything is made; how to call them is in
[scripting](../../scripting.md).

| Check | Code |
|---|---|
| the body, target or boundary is an object, or the Name or unique Label of one | `_utils.py:resolve_object` |
| the body is a profile or a piece made from one: "{} is not a profile" | `create_extend_cut_tool.py:piece_problem` |
| a bent body, target or boundary is [one the joint takes](README.md#bent-pieces) | `profile_chain.py:miter_problem`, `bent_problem`, `trimmed_profile.py:target_problem` |
| a sub-element exists; for a target it is a face | `_utils.py:check_subelement` |
| the joint is `Notch`, `End Miter` or `Extend Cut` (`make_target_joint`) | `_utils.py:check_choice` |
| `end`, when given, is `Start` or `End` (`make_end_miter_profile`) | `_utils.py:check_choice` |

The panel checks on the pair (one chain, folded corner, already cut, parallel, flat face) are not made here. A curved or
parallel target face fails at the recompute.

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
    P-->>U: the error of the trim, if it has one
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

`_put_back_edit` covers undo being disabled: it rewrites `TrimmingBoundary`, `TrimGap`, `KeepEnd`, `CutPath` and
`WholeEnds`, and restores expressions first. When the trim was deleted while the panel was open, it leaves the document
alone, because aborting
there would bring the trim back and recomputing would crash FreeCAD.

## Notch: create

The Notch reuses the Extend / Cut panel (`NotchTaskPanel(ExtendCutTaskPanel)`), with these differences:

- The target is a whole profile. A click on any face or edge picks the whole profile (`_target_faces` returns no
  face, `face_target = False`). Neither it nor the profiles to notch may be bent.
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
    opt OneCut
        T->>O: _notch_kept_piece, body.cut(cutter)
    end
    alt the cut tells the piece that reaches the far end
        T->>D: that piece is the Shape
    else no OneCut, nothing cut, or the cutter may hold the nearest part
        T->>O: BOPTools slice body with cutter
        T->>T: keep the piece nearest the far end section, cut the others
        T->>D: Shape
    end
    T->>D: structure data (cut angle "@ P")
```

`make_target_joint` sets `OneCut` on every new Notch (`trimmed_profile.py:cut_once`). A Notch saved without it is always
split: the one cut names the faces differently, and the holes and cutouts made on them could move.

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
