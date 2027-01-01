---
title: Cuts — data model
owner: sclMAX
sources:
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/miter_geometry.py
  - freecad/maxproframe/cut_ends.py
  - freecad/maxproframe/describe.py
  - freecad/maxproframe/_utils.py
verified: a65d5221
status: current
---

# Cuts — data model

A trim is a `Part::FeaturePython` object with a `TrimmedProfile` proxy, saved in the `.FCStd` document like any
FreeCAD object. It links the piece it wraps (`TrimmedBody`) and the target or targets it is cut against
(`TrimmingBoundary`). The piece it wraps may itself be a trim or a cutout, so one profile can carry a chain of
trims: `_utils.py:get_childrens_from_trimmedbody` walks that chain and `_utils.py:get_profile_from_trimmedbody` finds
the profile at its bottom.

```mermaid
erDiagram
    CONTAINER ||--o{ TRIMMED_PROFILE : "holds (place_in_container_of)"
    TRIMMED_PROFILE }o--|| TRIMMED_BODY : "TrimmedBody"
    TRIMMED_PROFILE ||--|{ BOUNDARY_ITEM : "TrimmingBoundary"
    BOUNDARY_ITEM }o--|| TARGET : "links object"
    BOUNDARY_ITEM |o--o| FLAT_FACE : "names face (Extend Cut only)"
    TRIMMED_BODY }o--|| PROFILE : "built on"
    PROFILE }o--|| PATH_EDGE : "Target"
    TRIMMED_PROFILE }o--o| CUSTOM_SECTION : "CustomProfile (global link)"
    TRIMMED_PROFILE ||--o| FACE_MEMORY : "remembers (runtime only)"
    TRIMMED_PROFILE {
        string Name "Name_Mt or Name_Tr"
        enum TrimmedProfileType
        enum KeepEnd
        length MiterGap
        length TrimGap
        bool MiterExtend
        floatlist BentMiters "hidden"
        string MiterEnd "hidden"
        string CutPath "hidden"
        bool WholeEnds "hidden"
    }
    TRIMMED_BODY {
        string kind "Profile, TrimmedProfile or ExtrudedCutout"
    }
    BOUNDARY_ITEM {
        link object
        string sub "FaceN, ?FaceN or empty"
    }
    FACE_MEMORY {
        string target_name
        string face_name
        vector point
        vector normal
    }
```

- **CONTAINER**: the closest folder, `App::Part` or Body that holds the wrapped piece. The factories call
  `ff_tools.py:place_in_container_of` before linking anything (`create_end_miter_tool.py:make_end_miter_profile`,
  `create_extend_cut_tool.py:make_target_joint`). Targets may sit in another container. The geometry brings them into
  the frame of the body's container (`trimmed_profile.py:in_frame_of`), and `TrimPlacementObserver` touches the trim
  when one of the containers moves (see [flows](flows.md#part-moved)).
- **TRIMMED_BODY**: `create_extend_cut_tool.py:piece_problem` accepts a profile, a trim or an extruded cutout (a drill
  hole is one). A bent one is taken as [README](README.md#bent-pieces) says. The panels refuse a piece and a target of
  one chain (`create_extend_cut_tool.py:_related`, `"{} cannot trim itself"`).
- **BOUNDARY_ITEM** by joint:
  - End Miter: one item per partner profile, as whole objects (`EndMiterTaskPanel._plan`: "a miter boundary is the
    partner profile, not one of its faces"). `TrimmedProfile.miter_planes` builds one plane per item, and after them a
    second one for an item that meets the body at both ends, when either is bent; with `MiterEnd`, only the one at that
    end.
  - Extend Cut: one item, `(target, ("FaceN",))` for a planar face, or `(target, ("",))` for a whole profile
    (`make_target_joint`). Only item `[0]` is read (`TrimmedProfile._extend_cut`).
  - Notch: one item, `(target, ("",))` (`create_notch_tool.py:make_notch_profile`). Only item `[0]` is read
    (`TrimmedProfile._notch`).
- **FACE_MEMORY** and the target moves are module dictionaries, not properties, so they are never saved:
  `trimmed_profile.py:_TARGET_FACES` and `_TRIM_MOVES`, keyed by `(document name, trim name)`. Every recompute writes
  both (`execute`, `_remember_target_face`). The faces are also read again on
  open (`TrimmedProfile.onDocumentRestored` → `take_target_face`) and after Undo / Redo
  (`TrimPlacementObserver.slotUndoDocument` → `remember_target_faces`). A trim without recorded moves counts as moved
  (`_moved_since_recompute`). The point and normal are stored in the frame of the path of the profile that the target is
  built on (`_face_snapshot`, `_target_frame`), so they survive a resize of the sketch. Of a bent target other things
  are remembered, only when the face is linked. See
  [states](states.md#extend-cut-target-face).
- Two more module dictionaries only save work: `trimmed_profile.py:_NOTCH_KEPT_START` (whether the piece a Notch kept
  reaches the start of its path, read by `TrimmedProfile.kept_start`) and `miter_geometry.py:SECTIONS` (the section
  wires of a profile at up to `SECTIONS_PER_PROFILE` = 8 path positions, reused while its shape is the same).

## Data dictionary

All properties come from `trimmed_profile.py:TrimmedProfile.__init__` unless noted. None is read-only unless
"read-only" says so (`setEditorMode(..., 1)`). Lengths are FreeCAD `PropertyLength` values in mm.

| Entity.field | Type | Meaning | Valid values | Units / precision | Written by |
|---|---|---|---|---|---|
| trim.MaxProFrameVersion | String | MaxProFrame version that created the object | `version.py:__version__` | — | `__init__` |
| trim.PID | String, read-only | Profile ID of the profile underneath | copied | — | `_update_structure_data` (`str(prof.PID)`) |
| trim.TrimmedBody | Link | Piece to be trimmed | profile, trim or cutout, not a trim in its own chain | — | factories (`make_end_miter_profile`, `make_target_joint`) |
| trim.TrimmingBoundary | LinkSubList | Targets (see BOUNDARY_ITEM above) | End Miter: ≥ 1 whole object. Extend Cut / Notch: 1 item | — | factories, `EndMiterTaskPanel._rebuild_preview`, `ExtendCutTaskPanel._retarget` / `_put_back_edit`, and `TrimmedProfile._keep_target_face` when it re-links a face it found again |
| trim.TrimmedProfileType | Enumeration | Joint kind, see [states](states.md#trimmedprofiletype) | `Notch`, `End Miter`, `Extend Cut` | — | `make_end_miter_profile`, `make_target_joint` |
| trim.MiterExtend | Bool | End Miter: extend the profile up to the miter plane | default `True` | — | `make_end_miter_profile`, `EndMiterTaskPanel._rebuild_preview`, `accept_edit` |
| trim.MiterGap | Length | End Miter: distance left between the two miter cut faces. Each plane is shifted by half of it (`_end_miter`: `MiterGap.Value / 2.0`) | ≥ 0, default 0 | mm | `make_end_miter_profile`, End Miter panel (`accept_edit` writes the same gap to the partner miters) |
| trim.TrimGap | Length | Extend Cut: distance between the profile end and the target plane (`extend_cut_plane`: `plane.shifted(TrimGap)`; [which face](flows.md#which-face-of-a-whole-target)). Notch: clearance all around the target (`_notch_cutter`) | ≥ 0, default 0. While editing it can be an expression (`expression_fields.bind`) | mm | `make_extend_cut_profile`, `make_notch_profile`, `ExtendCutTaskPanel._retarget` (not when an expression drives it) |
| trim.KeepEnd | Enumeration | Piece kept when the target crosses the profile, see [states](states.md#keepend) | `Auto`, `Start`, `End` (`KEEP_ENDS`). Missing on old trims means `Auto` | — | `TrimmedProfile.add_keep_end`, `ExtendCutTaskPanel._rebuild_preview` / `_retarget` / `_put_back_edit`; on a bent piece also `make_target_joint` and, on open, `trimmed_profile.py:keep_saved_end` |
| trim.BentMiters | FloatList (hidden, read-only) | End Miter or Extend Cut of a bent piece: the planes that cut its ends, those of the trims under it included, as its last recompute worked them out | five numbers per plane: end (0: A, 1: B), whether that end is extended, slope across the section (x, y), mm past the end | mm, in the frame of that end | `trimmed_profile.py:keep_bent_miters`, read by `bent_miters` |
| trim.WholeEnds | Bool (hidden, read-only) | Whether a beveled end that the trim extends is left whole, without a slot, see [flows](flows.md#beveled-end-that-is-extended) | `True` on new trims; missing on trims saved before it means `False` | — | `trimmed_profile.py:leave_ends_whole` (from `__init__` and the edit panels) |
| trim.OneCut | Bool (hidden, read-only) | Whether a Notch is made by one cut instead of by splitting its body, and an End Miter extends its piece by making it longer instead of joining a prism to each end, both faster. The piece is the same, but its faces are told by other names | `True` on new Notches and End Miters; missing on those saved before it, which are still made the old way for the holes and cutouts on them not to move | — | `trimmed_profile.py:cut_once` (`make_target_joint`, `make_end_miter_profile`) |
| trim.MiterEnd | String (hidden, read-only) | End Miter at one of the two corners where the piece and its partner meet: the end of the path of the piece it cuts | `Start`, `End` (end A and B of a bent piece); missing or empty means every end a partner meets | — | `trimmed_profile.py:set_miter_end` (`make_end_miter_profile`, `EndMiterTaskPanel._rebuild_preview`) |
| trim.CutPath | String (hidden) | Extend Cut of a bent piece: the kind of path its side was last chosen on, see [states](states.md#side-asked-again) | `Bent`, `Straight`; missing on a piece never bent | — | `execute` (the first one), `trimmed_profile.py:confirm_side` |
| trim.Family | String, read-only | Family of the profile | copied | — | `_update_structure_data` |
| trim.CatalogFamily | String, read-only | Catalog family, else Family | copied | — | `_update_structure_data` (adds the property to old trims) |
| trim.CustomProfile | LinkGlobal, read-only | Custom section of the profile | copied | — | `_utils.py:add_custom_profile_link`, `_update_structure_data`, `restore_custom_profile_link` on open |
| trim.SizeName | String, read-only | Size name of the profile | copied | — | `_update_structure_data` |
| trim.Material | String, read-only | Material of the profile | copied | — | `_update_structure_data` |
| trim.ApproxWeight | Float, read-only | "Approximate weight in Kilogram" of the **untrimmed** profile | copied | kg | `_update_structure_data` (`prof.ApproxWeight`) |
| trim.Price | Float, read-only | "Profile Price" of the **untrimmed** profile | copied | currency TBD (owner: sclMAX) | `_update_structure_data` (`prof.Price`) |
| trim.Width / trim.Height | Length, read-only | Section size | copied from `ProfileWidth` / `ProfileHeight` | mm | `_update_structure_data` |
| trim.Length | Length, read-only | Tape length: longest straight side along the path axis, else extent along the axis. A round section (`_utils.py:_is_round`) is always measured tip to tip. A bent piece: the same, on the straight bar it is bent from | > 0 | mm | `_update_structure_data` via `_utils.py:length_along_normal` (bent: the length `profile.py:Profile.mitered` returns); `restore_length` on open |
| trim.Cutout | Bool, read-only | "Has Cutout" | `False` | — | `__init__` only |
| trim.CuttingAngleA / B | String, read-only | Readable cut angle of each end | e.g. `"@ 45.0"`, `"@ P"` for a Notch, `"0.0"` for an end without a cut or bevel | degrees, 1 decimal | `_update_structure_data` via `_utils.py:readable_trimmed_cutting_angles` |
| trim.Shape | Part shape | Finished solid: body (extended when needed) minus the cut shapes. A bent piece: its profile made again with its ends cut | — | mm | `TrimmedProfile.makeShape`; bent: `TrimmedProfile.execute` |

Labels are not properties, but the factories set them: `<body Label>_Mt` for End Miter, and `<body Label>_Tr` for
Extend Cut and Notch (`make_end_miter_profile`, `make_target_joint`).

### Cut angles

`describe.py:trim_angles_by_end` gathers one value per trim cut in the chain, at the end `describe` puts its
treatment (A or B; an end it cannot read counts as B, and an angle it cannot read is `"?"`):

- Notch: `"P"` (the notch copies the target, so it has no single angle).
- End Miter: `round(MiterPlane.cut_angle(), 1)` for each plane.
- Extend Cut: `round(extend_cut_plane(...).cut_angle(), 1)`.

`_utils.py:readable_trimmed_cutting_angles` writes them as `"@ 45.0"` on their end. A trim cut replaces the profile
bevel of its end; an end without a cut shows its own bevel only: `"0.0"`, `"15.0"`, or `"10.0 / 20.0"` when it is
cut on both axes. With two or more cuts on one end, or none at all, `get_readable_cutting_angles` writes them.

`miter_geometry.py:MiterPlane.cut_angle` is the angle between the cut and a square cut. For the BOM and the piece
table, `cut_ends.py:cut_ends` re-reads the angles from the finished solid; those of a bent piece come from the
straight bar it is bent from, with its bevels and trims (`populate_ids.py:bent_cuts`). It returns e.g. `45.0 <80`, and the Ends
symbols `\_/`, `/_/` or `|_/`. When an end is not one flat cut (a notch), it falls back to `CuttingAngleA/B` and
gives no Ends symbol. So does a bent piece in error, and a straight round piece whose ends are cut in different planes
(nothing in its angles would tell it from another such piece). How a straight round piece is turned about its axis does
not count.

## Money rules

`Price` is copied unchanged from the profile. `profile.py:Profile.execute` computes it as
`UnitPrice * L / 1000`, with `L` the path length plus `OffsetA + OffsetB` (of a bent profile, its
developed length with its K-factor). The trim does no rounding and no
currency conversion. Currency: TBD (owner: sclMAX).

## Retention

Not applicable: trims exist only inside the user's `.FCStd` document and are deleted with it or by the user. The
in-memory dictionaries are dropped when the trim or its document is deleted
(`TrimPlacementObserver.slotDeletedObject`, `slotDeletedDocument`).

## Findings

- **Weight and price ignore the trim.** `ApproxWeight` and `Price` are the values of the untrimmed profile
  (`_update_structure_data`), while `Length` is the trimmed tape length. An Extend Cut that extends or shortens a
  profile, or a Notch, does not change them. Open question below.
- **Extra boundary items are ignored.** Extend Cut and Notch read only `TrimmingBoundary[0]`. Items added in the
  property editor have no effect and no warning, except that `execute` checks every item: a bent one puts a Notch
  in error, and an Extend Cut only when `miter_problem` refuses it. `describe.py:_trim_treatments` reports them as cutting nothing.
- **Two cuts on one end are written one on each end.** When one end has two cuts and the other none,
  `_utils.py:readable_trimmed_cutting_angles` passes both to `get_readable_cutting_angles`, which gives the first to
  `CuttingAngleA` and the second to `CuttingAngleB`. With three or more both read `"?"`. The lists are right where
  `cut_ends` reads the solid; where it falls back to these properties they show it too.

## Open questions

- Should `ApproxWeight` / `Price` of a trim follow its trimmed `Length`? TBD (owner: sclMAX)
- What currency is `Price` in? TBD (owner: sclMAX)
