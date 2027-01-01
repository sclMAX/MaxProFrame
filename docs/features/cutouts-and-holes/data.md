---
title: Cutouts and holes — data model
owner: sclMAX
sources:
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/create_extruded_cutout_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/populate_ids.py
  - freecad/maxproframe/bent_axis.py
verified: 5027b899
status: current
---

# Cutouts and holes — data model

A cutout and a drill hole are `Part::FeaturePython` objects with an `ExtrudedCutout` or `DrillHole` proxy and the
`Part::AttachExtensionPython` extension (`create_extruded_cutout_tool.py:make_extruded_cutout`,
`drill_hole.py:make_drill_hole`). Like every FreeCAD object they are saved in the `.FCStd` document. Each links the
piece it cuts and one face of that piece through `baseObject`. A cutout also links its sketch. A drill hole stores a
reference vertex and a snapshot of it instead.

```mermaid
erDiagram
    CONTAINER ||--o{ CUTOUT : "holds (place_in_container_of)"
    CONTAINER ||--o{ SKETCH : holds
    CUTOUT }o--|| BASE_PIECE : "baseObject object"
    CUTOUT }o--|| BASE_FACE : "baseObject sub FaceN"
    CUTOUT |o--o| SKETCH : "Sketch (cutout only)"
    SKETCH }o--o| BASE_FACE : "FlatFace (straight piece)"
    SKETCH }o--o| PATH_EDGE : "FrenetTN (bent piece)"
    SKETCH ||--o{ OUTLINE_EDGE : "external geometry"
    DRILL_HOLE ||--|| CUTOUT : "is a (subclass)"
    DRILL_HOLE ||--|| REFERENCE_SNAPSHOT : "Reference properties"
    BASE_PIECE }o--|| PROFILE : "chain ends at"
    BASE_PIECE }o--o| TRIM : "chain may pass"
    FOLDED_BAR }o--o{ CUTOUT : "Segments may fold it"
    CUTOUT }o--o| CUSTOM_SECTION : "CustomProfile (global link)"
    CUTOUT {
        string Name "Name_Ex or Name_Dh"
        enum CutType
        length ExtrusionLength
        int AlongBackwardCount
        int AlongForwardCount
        bool Cutout "always True"
    }
    DRILL_HOLE {
        string ReferenceVertex "VertexN"
        distance OffsetAlong
        distance OffsetAcross
        length Diameter
        bool HoleAtPoint
        bool CenterAlong
        bool CenterAcross
    }
    REFERENCE_SNAPSHOT {
        vector ReferencePoint
        vector ReferenceNormal
        string ReferenceName "FaceN/VertexM"
        vector ReferenceAnchor
        float ReferenceSide
        int ReferenceRun
        string ReferenceWarning
    }
    BASE_PIECE {
        string kind "profile, trim, cutout, drill hole, interlock piece, folded bar tube"
    }
```

- **CONTAINER**: the closest folder, `App::Part` or Body that holds the base piece. Both factories call
  `ff_tools.py:place_in_container_of` *before* the object links to its base, because "a Part receiving it later would
  drag in what the cutout links to" (`make_extruded_cutout`, `make_drill_hole`, `_create_from_selection`). The guided
  sketch goes in the same container, since "Sketcher rejects external geometry from outside the sketch's own container"
  (`make_cutout_sketch`).
- **BASE_PIECE** is anything `create_extend_cut_tool.py:piece_problem` accepts: a profile, a trim, or any
  object with `baseObject` (`_utils.py:is_extrudedcutout`), straight or bent. A bent piece in error and a Link to a bent
  piece are refused (`bent_axis.py:bent_path`). A click on a Folded Bar is replaced by the tube under the
  click, at its newest piece (`create_extruded_cutout_tool.py:face_at`, `DrillHoleTaskPanel._from_bar`). The cutout
  never links the bar itself. Pieces stack: `_utils.py:get_childrens_from_extrudedcutout` walks down the chain, and
  `get_profile_from_extrudedcutout` / `get_trimmedprofile_from_extrudedcutout` find the profile and the first trim
  under it.
- **BASE_FACE**: one face name. The guided panel and the Drill Hole panel accept only a planar face that does not
  face along the profile axis (`create_extruded_cutout_tool.py:face_problem`, `END_FACE_TOLERANCE = 1e-6`). On a bent
  piece it must be a flat side of a straight or of a bend (`bent_axis.py:bent_face_problem`). After the
  base changes, FreeCAD may rename the face `?FaceN`. A drill hole strips the prefix and finds the face again from
  its plane (`drill_hole.py:MISSING_ELEMENT_PREFIX`, `_resolve_face`), then links it by the name it has now
  (`DrillHole._keep_names`). A cutout of a straight piece with an Extend / Cut and no End Miter (`may_lengthen`) takes the face on the plane of its sketch, looking the same
  way, that the outline is on or would be moved along the piece, and links itself and its sketch to it before the sketch
  is recomputed (`extruded_cutout.py:follow_face`). When FreeCAD finds the face again by itself, the sketch standing on
  it is attached to it once more (`extruded_cutout.py:follow_found_face`), as 1.1.4 may lose it for the sketch alone.
  Without a face it fails with
  `Cutout / Hole: <body> no longer has the face <face>.` (`extruded_cutout.py:cut_face`), or FreeCAD does not recompute
  it when its sketch is in error.
- **SKETCH**: in the guided flow it is `<Name>_Sketch`, attached `MapMode = "FlatFace"` (`"FrenetTN"` on a bent piece, by the path edge of the bend next to its face: `_attach_along`; PATH_EDGE in the diagram), and the outline edges of the
  face are added with `addExternal`, so they are construction geometry and never form a cut wire
  (`make_cutout_sketch`, `face_outline`). Only closed wires cut (`ExtrudedCutout.execute`: `wire.isClosed()`).
- **REFERENCE_SNAPSHOT**: the vertex and face normal, stored local to the profile, so they move with it. On a bent piece
  they are stored in the layout of their run (`bent_axis.py:Stretch.lay`), so they follow it. See
  [states](states.md#drill-hole-reference).

## Data dictionary

Lengths and distances are FreeCAD `PropertyLength` / `PropertyDistance` values in mm. "Read-only" means
`setEditorMode(..., 1)`, and "hidden" means mode `2` or `"Hidden"`. `Shape` and the attachment properties of the
extension are left out.

### Cutout (`extruded_cutout.py:ExtrudedCutout.__init__`, inherited by drill holes)

| Entity.field | Type | Meaning | Valid values | Units / precision | Written by |
|---|---|---|---|---|---|
| cutout.MaxProFrameVersion | String | Version that created the object | `version.py:__version__` | — | `__init__` |
| cutout.PID | String, read-only | Profile ID of the profile underneath | copied | — | `_update_structure_data` (`str(prof.PID)`), `populate_ids.py:set_piece_pid`, `set_profile_pid` |
| cutout.baseObject | LinkSub | "SelectedFace": the piece cut and one face name | `(piece, ["FaceN"])` | — | factories; `DrillHoleTaskPanel._apply_to` / `_restore` (a drill hole can move to another face or piece); `DrillHole._keep_names`, `follow_face` (the name its face has now) |
| cutout.Sketch | Link | "The sketch for the cut". Hidden and `None` on a drill hole | sketch or `None` | — | `make_extruded_cutout` |
| cutout.ExtrusionLength | Length | "Length of the extrusion direction 1": the depth of a `Distance` cut | default `500.0`. Panel field range 0.01 to 1e6 (`MIN_DEPTH`, `MAX_DEPTH`) | mm | `CreateExtrudedCutoutTaskPanel._write`, `DrillHoleTaskPanel._apply_to`. Hidden unless `Distance` (`ExtrudedCutout.onChanged`) |
| cutout.CutType | Enumeration | How deep the cut goes, see [states](states.md#cuttype) | `Through All`, `Distance`, `One wall` (`CUT_TYPES`) | — | `__init__` (`Through All`), `CutoutTaskPanel.accept` (`One wall`), `DrillHole.__init__` (`One wall`), panels |
| cutout.Family / CatalogFamily / SizeName / Material | String, read-only | Copied from the profile. `CatalogFamily` falls back to `Family` | copied | — | `_update_structure_data` (adds `CatalogFamily` to old objects) |
| cutout.CustomProfile | LinkGlobal, read-only | Custom section of the profile | copied | — | `_utils.py:add_custom_profile_link`, `_update_structure_data`, `restore_custom_profile_link` (cutouts only) |
| cutout.ApproxWeight | Float, read-only | "Approximate weight in Kilogram" of the profile, **without** the holes | copied | kg | `_update_structure_data` |
| cutout.Price | Float, read-only | "Profile Price" of the profile | copied | currency TBD (owner: sclMAX) | `_update_structure_data` |
| cutout.Width / Height | Length, read-only | Section size | copied from `ProfileWidth` / `ProfileHeight` | mm | `_update_structure_data` |
| cutout.Length | Length, read-only | Tape length of the measured piece: the nearest Interlock piece underneath that sets its own length, else the trim, else the profile. On a bent piece, the `Length` that piece already has | > 0 | mm | `_update_structure_data` via `cut_length` (`measured_piece`, `_utils.py:length_along_normal`); `restore_cut_length` on open, which leaves a bent piece as it is |
| cutout.Cutout | Bool, read-only | "Has Cutout". Read by the BOM column "Drill/Cutout" and by ID grouping | `True` | — | `__init__` |
| cutout.CuttingAngleA / B | String, read-only | Readable cut angle of each end | as for trims, see [cuts data](../cuts/data.md#cut-angles) | degrees | `_update_structure_data` via `_utils.py:readable_trimmed_cutting_angles`, with the profile bevels and the cuts of the trim underneath, each on the end it is at |
| cutout.AlongBackwardCount / AlongForwardCount | IntegerConstraint | Copies of the sketch before / after it, along the profile path | 0 to 1000 (`MAX_COUNT`), step 1. Total with the sketch at most 1000 (`MAX_CUTOUTS`) | — | `_add_pattern_properties` (0), `CreateExtrudedCutoutTaskPanel._set_pattern` |
| cutout.CutoutWarning | String, read-only | Set when the sketch, or some copies of the pattern, cut nothing of a straight piece. Not on drill holes nor Interlock pieces | `""`, "Cutout / Hole: the sketch cuts nothing of …", "Cutouts that cut nothing of …", "Cutout / Hole: none of the … cutouts cuts anything of …" | — | `_add_warning_property` (`""`), `ExtrudedCutout.execute` via `_warn` |
| cutout.AlongBackwardPitch / AlongForwardPitch | Length | Distance between copies on that side | default `50.0` (`DEFAULT_PITCH`); panel 0.01 to 1e6 | mm | `_add_pattern_properties`, `_set_pattern` |

The pattern properties of a cutout and its warning are in the group `ExtrudedCutout`. `DrillHole.add_pattern_properties`
overrides the method with a no-op and adds its own set to the group `DrillHole` instead.

### Drill hole (`drill_hole.py:DrillHole.__init__` and helpers)

| Entity.field | Type | Meaning | Valid values | Units / precision | Written by |
|---|---|---|---|---|---|
| hole.ReferenceVertex | String | "Vertex of the face the hole is placed from" | `VertexN` of the base | — | `make_drill_hole`, `DrillHoleTaskPanel._apply_to`, `DrillHole._keep_names` (the name that vertex has now) |
| hole.OffsetAlong / OffsetAcross | Distance | From the picked point to the pattern origin, along / across the profile. Positive into the face, or toward the path end / a fixed side when centered (`centers`) | panel range ±1e6 (`MAX_OFFSET`), default 0 (`DEFAULT_OFFSET`) | mm | `_apply_to` |
| hole.Diameter | Length | Hole diameter | default `10.0` (`DEFAULT_DIAMETER`). Panel minimum 0.01 (`MIN_DIAMETER`). A new panel opens with the parameter `Drill Hole Diameter` | mm | `__init__`, `_apply_to` |
| hole.HoleAtPoint | Bool | "Drill a hole at the point the offsets give" | default `True` | — | `_add_pattern_properties`, `_apply_to` |
| hole.{Along,Across}{Backward,Forward}Count | IntegerConstraint | Holes added on that side of the point | 0 to 1000 (`MAX_COUNT`). Grid total at most 1000 and at least 1 (`MAX_HOLES`, `pattern_positions`) | — | `_add_pattern_properties`, `_migrate_count_pitch`, `_apply_to` |
| hole.{Along,Across}{Backward,Forward}Pitch | Length | Distance between the holes on that side | default `50.0` (`DEFAULT_PITCH`) | mm | same |
| hole.CenterAlong / CenterAcross | Bool | Measure the offset from the middle of the face length / width, not from the vertex | default `False` | — | `_add_center_properties`, `_apply_to` (set by the marker kind, see [states](states.md#reference-marker)) |
| hole.ReferencePoint | Vector, read-only hidden | Reference vertex, local to the profile | — | mm | `DrillHole._take` (new snapshot) |
| hole.ReferenceNormal | Vector, read-only hidden | Face normal, local to the profile | unit vector | — | `_take` |
| hole.ReferenceName | String, read-only hidden | `"<face>/<vertex>"` of the snapshot, by the names they have now. Any other name in `baseObject` and `ReferenceVertex` is a new pick | e.g. `Face3/Vertex5`; `""` asks for a new snapshot | — | `_take`, `_keep_names`, `_face_renamed`; `DrillHoleTaskPanel._apply_to` (`""` after a pick on a bent piece) |
| hole.ReferenceAnchor | Vector, read-only hidden | `profile.section_shift` when the snapshot was taken, so an anchor change moves the snapshot with the section | — | mm | `_add_reference_anchor`, `_take`, `onDocumentRestored` |
| hole.ReferenceSide | Float, read-only hidden | End of the face the vertex was on, along the profile | `1`, `-1`, `0` (`_side`, within `REFERENCE_TOLERANCE` = 0.001 mm) | — | `_add_reference_side`, `_take`, `onDocumentRestored` |
| hole.ReferenceRun | Integer, read-only hidden | Straight run or bend of a bent piece the reference is on, by its order from end A. `ReferencePoint` and `ReferenceNormal` are then those of that run laid out as a straight bar (`bent_axis.Stretch.lay`) | only on a hole that took its reference on a bent piece; back to `0` when it takes one on a straight piece | — | `_set_reference_run`, `_bent_reference`, `reference` |
| hole.PathRuns, cutout.PathRuns | String, read-only hidden | Straights and bends of the path when the hole or cutout was placed, from end A: `straight bend straight`; on a cutout also how the section sits on the path (offsets, rotation, anchor and mirror, `-` for a sketch attached to something else) and its place, `; 0/0/0/Center/Center/0/0; 2 0 0 1 2 +`: the run of its face and the way it looks in the section, the run of its sketch and whether it looks out of the face. In error when they are others now: see [states](states.md#place-on-a-bent-piece) | added the first time it is placed on a bent piece, and kept if the piece is straight later (`straight`) | — | `keep_runs`, `write_runs` |
| hole.ReferenceWarning | String, read-only | Set when the vertex is gone and the hole kept its place, or some holes of the pattern cut nothing; a line each. When no hole cuts, the object is in error instead | `""`, "The reference vertex changed: check the hole.", "Holes that drill nothing of …" with the place of the first three (`IDLE_LISTED`) | — | `ExtrudedCutout._warn`, `DrillHole.execute` |
| hole.Count / Pitch | legacy (1.5.0) | Holes from the point, `Pitch` apart | — | — | removed by `_migrate_count_pitch` on open |

Labels: `<base Label>_Ex`, `<base Label>_Sketch`, `<base Label>_Dh`. Internal names: `<base Name>_Ex` and so on
(factories). When a drill hole moves to another base, a label that still matches `<old Label>_Dh` followed by digits
becomes `<new Label>_Dh`, and a label the user set stays (`drill_hole.py:_relabel`).

### PID derivation

A cutout does not own an ID. On every recompute, `_update_structure_data` copies `PID` from the profile at the bottom
of its chain. When IDs are assigned, `populate_ids.py:profile_source` resolves a cutout to that profile, or to the last
piece left when the profile was deleted (`lost_base`). `set_piece_pid` writes the profile and every trim or cutout built on
it at once, "as their recompute copies it"; `set_profile_pid` writes only the profile and the piece it is given. Assignment and grouping are documented in [output](../output/README.md).

## Money rules

`Price` and `ApproxWeight` are copied unchanged from the profile (`_update_structure_data`). The profile formula is in
[cuts data](../cuts/data.md#money-rules). No rounding happens here. Currency: TBD (owner: sclMAX).

## Retention

Not applicable: the objects live only in the user's `.FCStd` file. Deleting one shows its base again, and its sketch
for a cutout. The base stays hidden when a Folded Bar folds it (`ViewProviderExtrudedCutout.onDelete`,
`ViewProviderDrillHole.onDelete`, `folded_bar.release_piece`). Deleting a cutout does not delete its sketch. Only
Cancel on a newly created cutout removes both (`CreateExtrudedCutoutTaskPanel._delete_cutout`).

## Findings

- **Weight and price ignore the holes.** `ApproxWeight` and `Price` are those of the uncut profile, while `Length`
  follows the measured piece. The same applies to trims ([cuts data findings](../cuts/data.md#findings)).

## Open questions

- Should `ApproxWeight` / `Price` of a cutout or drill hole subtract the removed material? TBD (owner: sclMAX)
- What currency is `Price` in? TBD (owner: sclMAX)
