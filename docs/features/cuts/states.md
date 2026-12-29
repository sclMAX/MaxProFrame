---
title: Cuts — states
owner: sclMAX
sources:
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
verified: dc999722
status: current
---

# Cuts — states

A trim has two enumerations, `TrimmedProfileType` and `KeepEnd` (see [data](data.md#data-dictionary)). An Extend Cut
also has two implicit states: whether the side it keeps was chosen on the path as it is now, and whether it can still
find the face it ends on. The panels' preview transaction is covered in [flows](flows.md).

## TrimmedProfileType

```mermaid
stateDiagram-v2
    state "Notch" as Notch
    state "End Miter" as EndMiter
    state "Extend Cut" as ExtendCut
    [*] --> Notch: TrimmedProfile.__init__ sets the value list
    Notch --> Notch: make_target_joint(joint = Notch)
    Notch --> EndMiter: make_end_miter_profile
    Notch --> ExtendCut: make_target_joint(joint = Extend Cut)
    EndMiter --> ExtendCut: property editor (unguarded)
    ExtendCut --> EndMiter: property editor (unguarded)
    EndMiter --> Notch: property editor (unguarded)
    Notch --> EndMiter: property editor (unguarded)
    ExtendCut --> Notch: property editor (unguarded)
    Notch --> ExtendCut: property editor (unguarded)
```

> Inferred: FreeCAD gives an `App::PropertyEnumeration` its first value (`Notch`) when the value list is assigned,
> so every trim is a Notch until its factory sets the type. No recompute runs in between.

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| (new) | Notch | object created | — | `trimmed_profile.py:TrimmedProfile.__init__` (`TrimmedProfileType = ["Notch", "End Miter", "Extend Cut"]`) |
| Notch | End Miter | End Miter preview built | panel planned a joint for the member | `create_end_miter_tool.py:make_end_miter_profile`, called from `EndMiterTaskPanel._rebuild_preview` |
| Notch | Extend Cut | Extend / Cut preview built | target and profile passed the panel checks | `create_extend_cut_tool.py:make_target_joint` via `make_extend_cut_profile`, called from `ExtendCutTaskPanel._rebuild_preview` |
| Notch | Notch | Notch preview built | same checks, whole-profile target | `create_notch_tool.py:make_notch_profile` → `make_target_joint` |
| any | any other | user edits the property | none | the property is not read-only. `ViewProviderTrimmedProfile.updateData` refreshes the icon on change (`signalChangeIcon`), and `setEdit` opens the panel of the new type |

The type picks the geometry in `TrimmedProfile.execute` (`JOINTS[fp.TrimmedProfileType]`; on a bent piece
`work_out_bent_miters`, and a Notch is refused), the cut angle in
`describe.py:trim_angles_by_end`, and the panel in `ViewProviderTrimmedProfile.setEdit`.
`miter_finger_interlock.py` and `tab_interlock.py` look for trims by type.

## KeepEnd

KeepEnd matters only while the target crosses the profile between its ends ("choosable":
`TrimmedProfile.kept_end`, `_target_crosses` for Notch, `_extend_cut_side` for Extend Cut). Otherwise there is only
one piece to keep and the Auto rule keeps it: the piece that reaches the end farthest from the target (Notch:
`_far_end_is_start`) or from the target plane (Extend Cut: `_extend_cut_side`). Flip side in the panel always picks the
other piece. A bent piece has [its own rule](#which-end-of-a-bent-piece-is-cut).

A straight Extend Cut against a whole profile looks for the face from the end farthest from the target, and Auto then
keeps the end farthest from that face. Near the middle they may differ, and the piece kept would look at the face from
behind, through the target (`_face_before`). A chosen side then ends on the face that looks at it; Auto raises, if the
piece really overlaps the target (`auto_goes_through`, `_extend_cut`), and Flip side goes between Start and End. The
error is "{}: the side to keep is not clear: this cut would leave it going through {}. Choose the side with Flip side."
The trim keeps its last shape until a side is chosen or the target moves away.

With a side chosen the Gap is measured from that near face, however large it is. On Auto a Gap that already keeps the
piece short of the near face is no error, and it is measured from the face Auto found, the far one (`_face_before`;
`tests/test_extend_cut_side.py:TestLargeGap`).

```mermaid
stateDiagram-v2
    [*] --> Auto: add_keep_end, or trim saved without KeepEnd
    Auto --> Start: Flip side [choosable, Auto keeps the end piece]
    Auto --> End: Flip side [choosable, Auto keeps the start piece]
    Start --> Auto: Flip side [Auto keeps the end piece]
    End --> Auto: Flip side [Auto keeps the start piece]
    Start --> End: Flip side [Start is also the Auto piece, Auto is not clear, or bent piece edited]
    End --> Start: Flip side [End is also the Auto piece, Auto is not clear, or bent piece edited]
    Start --> Auto: new target picked, or Apply and continue [straight piece]
    End --> Auto: new target picked, or Apply and continue [straight piece]
    Auto --> Start: bent piece whose end B is cut
    Auto --> End: bent piece whose end A is cut
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| (new) | Auto | trim created | — | `TrimmedProfile.add_keep_end` (from `__init__`). Old trims lack the property and `_chosen_far_start` reads them as `AUTO` |
| Auto | Start / End | trim of a bent piece created, previewed, or opened from a file saved on Auto | the end that is cut can be told: it is not in a bend and, for `make_target_joint`, nothing waits for a recompute (`_can_be_judged`) | `create_extend_cut_tool.py:_auto_end` (from `make_target_joint` and `ExtendCutTaskPanel._keep_end`), `trimmed_profile.py:keep_saved_end` |
| Auto | Start / End | Flip side button or double-click on a row | `choosable`. Otherwise the message "{}: the target does not cross the profile, there is no side to choose." | `create_extend_cut_tool.py:ExtendCutTaskPanel._flip` sets `keep_ends`, then `_rebuild_preview` / `_preview_edit` → `_retarget` writes `KeepEnd` |
| Start / End | Auto | Flip side back to the piece Auto keeps | Auto is clear (`_auto_unclear`); otherwise the side is written | `_flip` (`keep_ends.pop`), then `_retarget` |
| Start / End | End / Start | Flip side while editing a bent piece | no other trim of the piece cuts that end against the target (`_end_taken`): "{} is already cut against this target" | `_flip` (`_held`) |
| Start / End | Auto | another target picked | target differs from the current one. An edited trim of a bent piece keeps its end (`_held`) | `_set_target` (`self.keep_ends = {}`) |
| Start / End | (next trims Auto) | Apply and continue | trims committed | `apply_and_continue` (`self.keep_ends = {}`) |
| any | value at panel open | Cancel, or OK that fails while editing | — | `_put_back_edit` restores `_edit_before` |
| any | any | user edits the property | none | property not read-only; `TrimmedProfile.onChanged` then [confirms the side](#side-asked-again) |

When the panel writes Start or End on a trim saved without KeepEnd, `_retarget` first adds the property
(`TrimmedProfile.add_keep_end`).

### Which end of a bent piece is cut

Each end is taken along its own straight run (`trimmed_profile.py:TrimmedProfile._bent_cut_side`). The end nearest the
target plane along that run moves; of two as near, the one nearest the target, then end A. `Start` is end A and `End` is
end B. KeepEnd can choose while the plane crosses the lines of both ends, and also when both ends can go on to the
plane, as the two legs of a U before one beam. On a face of a bent target the end nearest the face goes first: its plane
goes on past it, and may be nearer to another leg.

The cut never goes to the end KeepEnd keeps: when the other end cannot finish on the target, the trim is in error. New
trims hold the end they cut (`_auto_end`), so a target moved later does not take the cut to the other leg. `Auto` set by
hand works the end out again at each recompute.

### Side asked again

```mermaid
stateDiagram-v2
    state "Side chosen on this kind of path" as Chosen
    state "Recompute error, last shape kept" as Asks
    [*] --> Chosen: first cut
    Chosen --> Asks: recompute, a bent path is straight now or the reverse
    Asks --> Chosen: recompute, the path is back to the other kind
    Asks --> Chosen: OK in the edit panel, with or without Flip side
    Asks --> Chosen: KeepEnd set by hand, also to its own value
    Chosen --> Asks: Cancel or Undo of that confirmation
```

The error is "{}: its path was bent and now is straight, or the other way round: edit this cut, check the side it keeps
and press OK, or change it with Flip side" (`TrimmedProfile.execute`, `asks_side`). The two ways to confirm need the body
of the trim out of error (`confirm_side`): of two trims that ask, the lower one goes first. What the panel shows then is
in [flows](flows.md#what-the-panels-select-show-and-scroll-to). Only an Extend Cut asks. Tests:
`tests/test_bent_straight_asks.py`.

Start and End name the ends of the path as it runs. An Extend Cut of a bent piece left with one straight edge, or bent
again, could keep the other part, so it asks: the hidden property `CutPath` holds the kind of path the side was chosen on
(`path_kind`), and `execute` fails while the path is of the other kind, with the last shape. `confirm_side` takes the path as
it is now, when the panel applies its values or `KeepEnd` is changed by hand, in the same undo step; a recompute never does.
Without `CutPath`, `chosen_path` tells it by `BentMiters`, which every recompute of a bent piece keeps: a cut without it was
made while the piece was straight, keeps nothing more, and asks when it is bent later, on Auto too: Auto takes the end nearest
the target, which on the bent piece may be that of the other leg. Set by hand on a bent piece, `Auto` was chosen on it and goes
on working the side out. Not told: a line drawn again from its other end, and a reversed wire.

## Extend Cut target face

An Extend Cut that ends on a face links it by name (`TrimmingBoundary = [(target, ("FaceN",))]`). It also remembers
the plane of that face in memory (`_TARGET_FACES`, see [data](data.md)). On each recompute,
`TrimmedProfile.target_face` reconciles the two. When it finds the face under another name, `_extend_cut`
re-links it (`_keep_target_face`).

```mermaid
stateDiagram-v2
    state "Whole target (no face)" as Whole
    state "Face remembered" as Remembered
    state "Lost face (?FaceN)" as Lost
    state "Name on another face" as Moved
    state "Ends on named face, not remembered" as Unsure
    state "Recompute error" as Failed
    [*] --> Remembered: face link set, document opened, Undo or Redo
    [*] --> Whole: link with empty sub-element
    Remembered --> Lost: target changes, FreeCAD drops the name
    Remembered --> Moved: target changes, the name lands off the plane
    Lost --> Remembered: recompute finds a face on the plane, re-links
    Moved --> Remembered: recompute finds a face on the plane, re-links
    Moved --> Unsure: no face on the plane, named face is flat
    Lost --> Failed: no face on the plane
    Unsure --> Remembered: a face returns to the plane
    Failed --> Remembered: a face returns to the plane, or a new face picked
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| (new) | Face remembered | `TrimmingBoundary` set outside a recompute or restore, document opened, Undo / Redo | linked face is flat | `TrimmedProfile.onChanged`, `onDocumentRestored`, `TrimPlacementObserver.slotUndoDocument` / `slotRedoDocument` → `take_target_face` |
| Face remembered | Face remembered | recompute | named face on the remembered plane | `target_face` returns `(named, sub, True)`. `_remember_target_face` refreshes the memory |
| Lost / Moved | Face remembered | recompute | a flat face of the target lies on the remembered plane (same name first, else nearest) | `_face_on_plane`, then `_keep_target_face` (`fp.TrimmingBoundary = [(target, (found[1],))]`) |
| Moved | Ends on named face | recompute | no face on the plane and the named face is flat | `target_face` returns `(named, sub, False)`, and `_remember_target_face` keeps the old memory |
| Lost | Recompute error | recompute | no face on the plane | `MiterError("Extend / Cut: the target face {} of {} is not planar.")` |

Tolerances: `FACE_TOLERANCE = 1e-3` mm and `FACE_ANGLE_TOLERANCE = 1e-5` rad (`trimmed_profile.py`). Tests:
`tests/test_extend_cut_lost_face.py`, `tests/test_extend_cut_wrong_face.py`,
`tests/test_extend_cut_named_face_kept.py`.

### Bent target

The face of a bent target is a flat side of a straight run (`trimmed_profile.py:_straight_sides`). Its name says nothing
once the runs change, so `TrimmedProfile._bent_target_face` never goes by it. What is remembered in `_TARGET_FACES`
when the face is linked is:

- the edges of the path, in order (`bent_axis.py:path_marks`, `same_path`): the names their lines have in the sketch, or
  their place in an object without such names; and whether the piece is attached to them;
- the run, the way the face looks in the frame of the path there, and which one it is, counted from the inside, of the
  parallel planes of that run (`_side_place`).

A recompute only looks for the face that matches all of it, never for another one. The piece may move, and change
its lengths, radii or size (over a wire, whose edges have no names, only its size: a new length or radius asks). When none matches, the trim is in error and its link becomes `?FaceN`, so that it goes on
asking once saved and opened; the path as it was, also by Undo, brings the cut back while the document is open. While a
copy is made its lines have no names yet: its first recompute tells them by their place, and keeps the names.

The names a recompute links are in no Undo step. So after an Undo or Redo the face stays remembered as it was
(`_link_untouched`), and is read again from the link only when that step set the link. Known limit: a change of the
section and then another face picked, both undone, both redone without a recompute between them, and the pick undone
again. The link brought back then has the name the face had before the change of the section, and the cut may end on the
other side of the leg, without an error. So may it when the line of a leg is moved in the sketch to run towards the other
side, instead of drawn again: it is still the same line. Tests: `tests/test_extend_cut_to_bent_run.py`.

## Findings

- **F1: type, body and targets are editable without a guard.** `TrimmedProfileType`, `KeepEnd`, `TrimmedBody` and
  `TrimmingBoundary` are not read-only (`TrimmedProfile.__init__` calls `setEditorMode` only on profile data). A type
  change reinterprets data built for another joint. An End Miter turned into an Extend Cut or Notch keeps only its
  first partner (`TrimmingBoundary[0]`) and ignores `MiterGap`. An Extend Cut turned into a Notch drops its face.
  `ViewProviderTrimmedProfile.updateData` reacts to the change, so the code tolerates it.
  > Inferred: the panels never change the type of an existing trim, so a type change is unintended. Confirm under
  > [README open questions](README.md#open-questions).
- **F2: a KeepEnd that cannot apply is ignored silently on a straight piece.** When the target does not cross the
  profile, `_notch_kept_start` and `_extend_cut_side` ignore `Start` / `End` set in the property editor. The panel
  refuses that case with a message; the property editor gives no feedback. On a bent piece it is an error
  (`_bent_cut_side`).
- **F3: a lost face reports "is not planar".** When the linked face is lost and no face is left on the remembered
  plane, `target_face` raises "the target face ?FaceN of X is not planar". The face is missing, not curved.
- **F4: the face memory is not saved.**
  > Inferred: `_TARGET_FACES` is in memory only, and `take_target_face` forgets the face when the saved link reads
  > `?FaceN`. A document saved while an Extend Cut was in the "Recompute error" state cannot find its face again
  > after reopening; the user has to pick a new face in the panel.
- **F5: a trim whose body or target is gone is not in error.** `TrimmedProfile.execute` returns without raising when
  `TrimmedBody` is None or `TrimmingBoundary` is empty, so FreeCAD reports the trim as valid with its last shape.
  `populate_ids.py:_unseen_error` covers the case of the target for the IDs ("what it is trimmed to is gone"), and that
  of a target in error, after which FreeCAD does not recompute the trim ("what it is trimmed to, X, is in error (…)").
