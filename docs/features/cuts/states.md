---
title: Cuts — states
owner: sclMAX
sources:
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
verified: 0e7f30c
status: current
---

# Cuts — states

A trim has two enumerations, `TrimmedProfileType` and `KeepEnd` (see [data](data.md#data-dictionary)). An Extend Cut
also has a third, implicit state: whether it can still find the face it ends on. The panels' preview transaction is
covered in [flows](flows.md).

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

The type picks the geometry in `TrimmedProfile.execute` (`JOINTS[fp.TrimmedProfileType]`), the cut angle in
`describe.py:trim_angles_by_end`, and the panel in `ViewProviderTrimmedProfile.setEdit`.
`miter_finger_interlock.py` and `tab_interlock.py` look for trims by type.

## KeepEnd

KeepEnd matters only while the target crosses the profile between its ends ("choosable":
`TrimmedProfile.kept_end`, `_target_crosses` for Notch, `_extend_cut_side` for Extend Cut). Otherwise there is only
one piece to keep and the Auto rule keeps it: the piece that reaches the end farthest from the target
(`_far_end_is_start`). Flip side in the panel always picks the other piece.

A straight Extend Cut against a whole profile looks for the face from the end farthest from the target, and Auto then
keeps the end farthest from that face. Near the middle they may differ, and the piece kept would look at the face from
behind, through the target (`_face_before`). A chosen side then ends on the face that looks at it; Auto raises, if the
piece really overlaps the target (`auto_goes_through`, `_extend_cut`), and Flip side goes between Start and End.

```mermaid
stateDiagram-v2
    [*] --> Auto: add_keep_end, or trim saved without KeepEnd
    Auto --> Start: Flip side [choosable, Auto keeps the end piece]
    Auto --> End: Flip side [choosable, Auto keeps the start piece]
    Start --> Auto: Flip side [Auto keeps the end piece]
    End --> Auto: Flip side [Auto keeps the start piece]
    Start --> End: Flip side [Start is also the Auto piece]
    End --> Start: Flip side [End is also the Auto piece]
    Start --> Auto: new target picked, or Apply and continue
    End --> Auto: new target picked, or Apply and continue
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| (new) | Auto | trim created | — | `TrimmedProfile.add_keep_end` (from `__init__`). Old trims lack the property and `_chosen_far_start` reads them as `AUTO` |
| Auto | Start / End | Flip side button or double-click on a row | `choosable`. Otherwise the message "{}: the target does not cross the profile, there is no side to choose." | `create_extend_cut_tool.py:ExtendCutTaskPanel._flip` sets `keep_ends`, then `_rebuild_preview` / `_preview_edit` → `_retarget` writes `KeepEnd` |
| Start / End | Auto | Flip side back to the piece Auto keeps | — | `_flip` (`keep_ends.pop`), then `_retarget` |
| Start / End | Auto | another target picked | target differs from the current one | `_set_target` (`self.keep_ends = {}`) |
| Start / End | (next trims Auto) | Apply and continue | trims committed | `apply_and_continue` (`self.keep_ends = {}`) |
| any | value at panel open | Cancel, or OK that fails while editing | — | `_put_back_edit` restores `_edit_before` |
| any | any | user edits the property | none | property not read-only |

When the panel writes Start or End on a trim saved without KeepEnd, `_retarget` first adds the property
(`TrimmedProfile.add_keep_end`).

Start and End name the ends of the path as it runs. The trim keeps in the hidden property `KeptTips` the two tips its last
good recompute saw (`path_tips`), only on a path its own object draws: a sketch without external geometry, a Draft line or
wire, a Part line (`_draws_itself`). `end_held` finds the tip that is cut in the path as it runs now (`_tip_now`): by its
edge, which FreeCAD names in a sketch, or by the two points of the path, each where the other one was. At the other end,
`execute` changes KeepEnd to the other name, the same tip. When it cannot be known KeepEnd stays, and names an end of the
path as it runs; no error comes from it. A KeepEnd that is not the one kept was chosen since; Auto, and a KeepEnd with an
expression, keep nothing. A path made from another object is left out on purpose: FreeCAD does not tell which object an
edge was drawn from, and one turned with its source looks like one that runs the other way.
Code: `trimmed_profile.py:end_held`, `path_tips`, `_tip_now`.

## Extend Cut target face

An Extend Cut that ends on a face links it by name (`TrimmingBoundary = [(target, ("FaceN",))]`). It also remembers
the plane of that face in memory (`_TARGET_FACES`, see [data](data.md)). On each recompute,
`TrimmedProfile.target_face` reconciles the two. When it finds the face under another name, `_extend_cut`
re-links it.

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
| Lost / Moved | Face remembered | recompute | a flat face of the target lies on the remembered plane (same name first, else nearest) | `_face_on_plane`, then `_extend_cut` (`fp.TrimmingBoundary = [(target, (found[1],))]`) |
| Moved | Ends on named face | recompute | no face on the plane and the named face is flat | `target_face` returns `(named, sub, False)`, and `_remember_target_face` keeps the old memory |
| Lost | Recompute error | recompute | no face on the plane | `MiterError("Extend / Cut: the target face {} of {} is not planar.")` |

Tolerances: `FACE_TOLERANCE = 1e-3` mm and `FACE_ANGLE_TOLERANCE = 1e-5` rad (`trimmed_profile.py`). Tests:
`tests/test_extend_cut_lost_face.py`, `tests/test_extend_cut_wrong_face.py`,
`tests/test_extend_cut_named_face_kept.py`.

## Findings

- **F1: type, body and targets are editable without a guard.** `TrimmedProfileType`, `KeepEnd`, `TrimmedBody` and
  `TrimmingBoundary` are not read-only (`TrimmedProfile.__init__` calls `setEditorMode` only on profile data). A type
  change reinterprets data built for another joint. An End Miter turned into an Extend Cut or Notch keeps only its
  first partner (`TrimmingBoundary[0]`) and ignores `MiterGap`. An Extend Cut turned into a Notch drops its face.
  `ViewProviderTrimmedProfile.updateData` reacts to the change, so the code tolerates it.
  > Inferred: the panels never change the type of an existing trim, so a type change is unintended. Confirm under
  > [README open questions](README.md#open-questions).
- **F2: a KeepEnd that cannot apply is ignored silently.** When the target does not cross the profile,
  `_notch_kept_start` and `_extend_cut_side` ignore `Start` / `End` set in the property editor. The panel refuses that
  case with a message; the property editor gives no feedback.
- **F3: a lost face reports "is not planar".** When the linked face is lost and no face is left on the remembered
  plane, `target_face` raises "the target face ?FaceN of X is not planar". The face is missing, not curved.
- **F4: the face memory is not saved.**
  > Inferred: `_TARGET_FACES` is in memory only, and `take_target_face` forgets the face when the saved link reads
  > `?FaceN`. A document saved while an Extend Cut was in the "Recompute error" state cannot find its face again
  > after reopening; the user has to pick a new face in the panel.
