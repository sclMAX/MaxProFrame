---
title: Cutouts and holes — states
owner: sclMAX
sources:
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/create_extruded_cutout_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/view_restore.py
verified: dc999722
status: current
---

# Cutouts and holes — states

Neither object has a status field. What changes state here: the `CutType` enumeration, the pattern on / off, the
origin the drill hole offsets are measured from, the place on a bent piece, the warnings `CutoutWarning` and `ReferenceWarning`, the life of a new cutout across
its three dialogs, the Drill Hole panel, and the upgrades applied when a document is opened.

## CutType

```mermaid
stateDiagram-v2
    state "Through All" as ThroughAll
    state "One wall" as OneWall
    [*] --> ThroughAll: ExtrudedCutout.__init__
    [*] --> OneWall: guided cutout or DrillHole.__init__
    ThroughAll --> Distance: user picks Distance
    OneWall --> Distance: user picks Distance
    Distance --> ThroughAll: user picks Through All
    Distance --> OneWall: user picks One wall
    ThroughAll --> OneWall: user picks One wall
    OneWall --> ThroughAll: user picks Through All
```

| From | To | Trigger | Guard / effect | Code |
|---|---|---|---|---|
| — | `Through All` | object created (direct face + sketch path) | — | `extruded_cutout.py:ExtrudedCutout.__init__` |
| — | `One wall` | guided cutout OK | set after `make_extruded_cutout` | `create_extruded_cutout_tool.py:CutoutTaskPanel.accept` (`GUIDED_CUT_TYPE`) |
| — | `One wall` | drill hole created | — | `drill_hole.py:DrillHole.__init__` (`DEFAULT_CUT_TYPE`) |
| any | any | combo in the panel, or the property editor | `ExtrusionLength` is shown only for `Distance`, hidden otherwise | `CreateExtrudedCutoutTaskPanel._write`, `DrillHoleTaskPanel._apply_to`, `ExtrudedCutout.onChanged` |

What each value does in `extruded_cutout.py:cut_tools`. The tools extrude along `-normal`, so they cut into the piece
from the face.

- `Through All`: the faces are extruded by the diagonal of the bounding box plus the distance from the sketch (or the
  hole centers) to its center. On a bent piece they go only to the far side of the section (`bent_depth`): both `execute`
  methods then pass that depth as a `Distance` cut, and `CutType` stays `Through All`.
- `Distance`: the faces are extruded by `ExtrusionLength`.
- `One wall`: each region is extruded as deep as the wall under it. `one_wall_depth` returns `thickness + min(thickness,
  gap) / 2`, from the thinnest reading over `WALL_SAMPLES = 5` × 5 grid points. A region with no wall under it is
  skipped. When no region has a wall, a cutout leaves a straight piece uncut, with the warning below. A cutout of a bent
  piece and a drill hole are in error.

## Cutout warning

`CutoutWarning` says what of a cutout cuts nothing of a straight piece. `ExtrudedCutout.execute` sets it at every recompute,
and the object stays valid. An empty or open sketch, and a cutout in error, have none. The Report view gets a text once,
until it changes (`ExtrudedCutout._warn`). On a bent piece a cutout that cuts nothing is in error instead.

| Text | When | Code |
|---|---|---|
| `""` | the sketch, or every copy of the pattern, cuts something | `ExtrudedCutout._cut` |
| the sketch cuts nothing | no pattern, and the piece is whole after the cut (`cuts_nothing`, then `idle_tools`) or no region has a wall | `_idle_warning` |
| how many copies, and the place of the first three (`IDLE_LISTED`) | some copies of the pattern cut nothing (`idle_tools`, one boolean for all) | `_idle_warning`, `idle_text` |
| none of the copies | no copy cuts | `_idle_warning` |

## Pattern on / off

The pattern has no property of its own. The panels derive "checked" from the counts, and unchecking writes zero
counts while the fields keep their values.

| Object | Opens checked when | Unchecked writes | Total shown | Code |
|---|---|---|---|---|
| Cutout | any `Along*Count > 0`, or an expression on a count | both counts `0`, and expressions on counts are removed (Cancel restores them) | `1 + backward + forward` ("Pattern: 4 cutouts") | `CreateExtrudedCutoutTaskPanel._build_pattern`, `_write`, `_pattern_title` |
| Drill hole | `HoleAtPoint` off, or any count `> 0` | `HoleAtPoint = True` and every count `0` | `len(along) × len(across)` ("Pattern: 9 holes") | `DrillHoleTaskPanel._build_pattern`, `_pattern_wanted`, `drill_hole.py:pattern_count` |

Positions: `extruded_cutout.py:axis_positions` gives the backward positions from the farthest one, then `0` when the
point is included, then the forward positions. A cutout always includes the sketch (`pattern_offsets`). A drill hole
makes the grid of along × across positions, and an axis with no holes still holds the line of the point
(`drill_hole.py:_pattern_axes`, `pattern_positions`).

## Reference marker

One click on a marker is the whole drill hole reference (`DrillHoleTaskPanel._take`).

| Marker kind | `ReferenceVertex` | `CenterAlong` | `CenterAcross` | Offsets measured from |
|---|---|---|---|---|
| `corner` | that vertex | `False` | `False` | the vertex, positive into the face |
| `along` (middle of an edge parallel to the profile) | current vertex if it is an end of that edge, else its first end | `True` | `False` | middle of the face length along, the vertex across |
| `across` (middle of any other straight edge) | as above | `False` | `True` | middle of the face width across, the vertex along |
| `center` | current vertex if it is a corner, else the first corner | `True` | `True` | the middle of the face both ways |

A centered direction is fixed whatever the vertex: along points toward the end of the profile path, and across is
`normal × along` (`drill_hole.py:_plane_axes`). Picking another face resets both flags (`_measure_from_corner`).

On a bent piece the markers are those of the straight or bend the reference corner is in, and the middles and the center
are taken along the neutral axis (`DrillHoleTaskPanel._markers`, `_run_middles`, `drill_hole.py:bent_face_origin`). A
click on the face looks for the nearest marker in every run the face goes along (`every_run`).

## Drill hole reference

The first line of `ReferenceWarning` is the only persisted state of the reference. `DrillHole.reference`, or
`_bent_reference` on a bent piece, re-evaluates it on every recompute. A second line, about holes that drill nothing, is
independent of it (`DrillHole.execute`).

```mermaid
stateDiagram-v2
    state "Placed (warning empty)" as Placed
    state "Kept in place (warning set)" as Lost
    [*] --> Placed: new snapshot
    Placed --> Placed: vertex found by name, at its place, or slid along
    Placed --> Lost: no vertex at the snapshot and none slid, or face gone
    Lost --> Placed: vertex back at its place
    Lost --> Placed: user picks a face or vertex (new snapshot)
    Lost --> Lost: still not found
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — / any | Placed | recompute with `ReferenceName != "<face>/<vertex>"` | face must be planar, else `Drill Hole: <face> of <body> is not planar.` | `DrillHole.reference` (writes `ReferencePoint`, `ReferenceNormal`, `ReferenceName`, `ReferenceAnchor`, `ReferenceSide`) |
| Placed | Placed | recompute | `_resolve_vertex`: named vertex within 0.001 mm of the snapshot, else the nearest vertex within 0.001 mm. Then `_follow_along`: the outermost vertex on the line along the profile at the stored `ReferenceSide` | `reference`, `_snapshot`, `_resolve_face` |
| Placed on a bent piece | Placed, Lost, or in error | recompute | the same, within the run `ReferenceRun`; in error when the path has other straights and bends (`PathRuns`), its side is curved or across the piece now, a trim left nothing of the run (`_run_gone`), or a hole is past its end | `_bent_reference`, `bent_centers` |
| Placed | Lost | recompute | no vertex and no slid vertex, or no face on the snapshot plane. The hole is drilled at the snapshot point | `reference`, `_warn` (also a Report view warning `<Label>: The reference vertex changed: check the hole.`, once until it changes) |
| Lost | Placed | recompute, or a new pick in the panel | as in the first two rows | `reference`, `_warn("")` |

### Which corner a hole is measured from

The hole is measured from the corner named by `baseObject` and `ReferenceVertex`. FreeCAD numbers faces and vertices
again when the piece changes, so a name alone does not say whether the corner is another one.

| What happens | Effect on the corner | Code |
|---|---|---|
| The user picks another face or vertex, or a script or an expression sets another name | another corner: the names no longer match `ReferenceName`, so the recompute takes a new snapshot | `DrillHole.reference`, `_bent_reference` |
| A pick on a bent piece, also of the same face and vertex | taken again: the panel empties `ReferenceName` | `DrillHoleTaskPanel._picked`, `_apply_to` |
| FreeCAD renames the face while it recomputes the piece underneath | same corner: `ReferenceName` takes the new name | `DrillHole.onChanged`, `_face_renamed`, `_is_recomputing` |
| The corner is found again under another name | same corner: `baseObject`, `ReferenceVertex` and `ReferenceName` take the names of now. A name given by an expression stays | `DrillHole._keep_names` |
| An end of the piece moves along the profile | same corner, at its new place | `drill_hole.py:_follow_along` |
| The anchor moves the section, set anew or with another width or height | same corner: the snapshot moves by the difference of `section_shift` | `DrillHole._snapshot` |
| The corner is gone | the hole stays at the snapshot, with the warning | `DrillHole.reference` |

While the panel is open it takes the new names after each recompute, unless the user picked something else meanwhile
(`DrillHoleTaskPanel._follow_names`). Cancel puts back the whole snapshot (`_restore_edit`, `REFERENCE_PROPERTIES`).

## Place on a bent piece

`PathRuns` keeps where a hole or cutout was placed on a bent piece ([data](data.md#drill-hole-drill_holepydrillhole__init__-and-helpers)).
When the piece no longer matches it, the object is in error and keeps its last shape, as its face name may stand for
another face.

```mermaid
stateDiagram-v2
    state "Placed (PathRuns matches)" as Placed
    state "In error (PathRuns differs)" as Moved
    [*] --> Placed: first recompute on the piece
    Placed --> Placed: other lengths, radii or angles
    Placed --> Moved: other runs, section moved, or other side
    Moved --> Placed: piece back as it was
    Moved --> Placed: placed again by the user
```

| Object | Goes in error when | Placed again by | Code |
|---|---|---|---|
| Drill hole, cutout | the path has other straights and bends. A straight bar bent over one arc, or back, is still one run | hole: a click on its face or a marker; cutout: double-click and OK | `extruded_cutout.py:runs_changed` |
| Cutout whose sketch goes with the path (`FrenetTN`) | the offsets, rotation, anchor or mirror of the profile changed | double-click and OK | `section_moved` |
| Cutout | its face is another side, or its sketch is in another run | double-click and OK | `side_changed` |

Opening the depth panel on such a cutout empties `PathRuns` and recomputes, so the preview shows the cutout where it is
now. OK leaves it there. Cancel puts the old value back, and the error with it (`CreateExtrudedCutoutTaskPanel.__init__`,
`reject`). A script does the same with `ReferenceName = ""` on a hole, or `write_runs(cutout, "")`
([scripting](../../scripting.md#holes-and-cutouts)).

## New cutout (guided)

```mermaid
stateDiagram-v2
    state "Face panel" as FacePanel
    state "Sketch in edit" as Sketch
    state "Depth panel, created" as Depth
    [*] --> FacePanel: Cutout / Hole command
    FacePanel --> [*]: Cancel (nothing created)
    FacePanel --> FacePanel: OK without face, or recompute failed
    FacePanel --> Sketch: OK, Create Cutout committed
    Sketch --> Depth: sketch closed
    Depth --> Sketch: Edit sketch (values committed)
    Depth --> Depth: Cancel, answer No
    Depth --> [*]: OK (Edit Cutout committed)
    Depth --> [*]: Cancel, answer Yes (Delete Cutout)
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| Face panel | Face panel | OK | no live face: message "Select a planar face …". Or `_failures([sketch, cutout])` is not empty, or an exception: `abortTransaction`, error shown | `CutoutTaskPanel.accept` |
| Face panel | Sketch in edit | OK | transaction `Create Cutout` committed. The sketch opens only when no other task dialog is open | `CutoutTaskPanel.accept`, `_edit_sketch` |
| Sketch in edit | Depth panel | `slotResetEdit` of that sketch | cutout still in the document, no dialog open | `_DepthAfterSketch.slotResetEdit`, `_show_depth_panel` |
| Depth panel | Sketch in edit | **Edit sketch** | `Sketch` is set; `commitTransaction` first | `CreateExtrudedCutoutTaskPanel._edit_sketch`, `_close_for_sketch` |
| Depth panel | end | OK | loops `_write` + `recompute` until no change is pending, then commits | `CreateExtrudedCutoutTaskPanel.accept` |
| Depth panel | end | Cancel + Yes | `created` | `reject`, `_delete_cutout` (`release_piece`, removes cutout and sketch) |

An existing cutout opened by double-click goes through the same depth panel with `created=False`. Cancel then aborts
and puts back the cut type, depth, pattern and expressions it opened with, and `PathRuns` when the panel placed the cutout
again (`reject`).

## Drill Hole panel (creating)

```mermaid
stateDiagram-v2
    state "No face" as NoFace
    state "Face, no point" as FaceOnly
    state "Preview (transaction open)" as Preview
    [*] --> NoFace: command, empty selection
    [*] --> Preview: preselected face and vertex
    NoFace --> Preview: click a face (nearest marker)
    NoFace --> FaceOnly: face selected without a point
    FaceOnly --> Preview: click a vertex or marker
    Preview --> Preview: value change, pick, or failed recompute
    Preview --> NoFace: Apply and continue
    Preview --> [*]: OK
    NoFace --> [*]: OK after an Apply and continue
    NoFace --> [*]: Cancel
    FaceOnly --> [*]: Cancel
    Preview --> [*]: Cancel (abortTransaction)
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| No face | Preview | click on a face with a point | `_piece_problem`, `face_problem` and `piece_problem` pass. The nearest marker is taken | `DrillHoleTaskPanel._pick`, `_take` |
| Face, no point | Preview | click on a vertex of the face, or on a marker | the vertex is on the face (`_vertex_problem`) | `_pick`, `pick_marker` |
| any with face and point | Preview | `_update_preview` | `Update automatically` is checked, or forced by OK / Apply. Opens `Create Drill Hole`. A new base replaces the preview (`_drop_preview`, `_make_preview`) | `_preview`, `_open_transaction` |
| Preview | Preview | recompute fails | `_error` set from `_failures([obj])` or the exception. OK and Apply refuse while it is set | `_preview`, `accept`, `apply_and_continue` |
| Preview | No face | **Apply and continue** | no `_error`. Commits, keeps the values, forgets the face and the point | `apply_and_continue` |
| Preview | end | OK | `_update_preview(force=True)` without error, then `commitTransaction` and the diameter is remembered | `accept`, `_remember_diameter` |
| No face | end | OK | `_applied` and no face: closes with no change | `accept` |
| No face | No face | OK | nothing applied yet: message "Select a planar face …" | `accept`, `_missing` |
| any | end | Cancel, or FreeCAD closes the dialog | aborts. A leftover preview (undo disabled) is removed by hand | `reject`, `closed`, `_discard_preview` |

The status line shows `No preview`, `Pending changes` (panel values differ from the last preview) or `Preview updated`
(`_show_status`). While editing (`edited`), the edited hole is the preview inside `Edit Drill Hole`. OK with nothing
changed aborts, so it leaves no Undo step, and Cancel restores the stored values (`accept`, `_restore_edit`). On a bent
piece a pick counts as a change only when the snapshot it takes is another one.

## Upgrades on open

| Object saved before | Upgrade | Code |
|---|---|---|
| Cutout without `One wall` | enumeration list replaced, value kept | `ExtrudedCutout.onDocumentRestored` |
| Cutout without pattern | `AlongBackward/Forward` Count `0`, Pitch `50` | `ExtrudedCutout.add_pattern_properties` |
| Cutout without `CutoutWarning` | the property, empty until the next recompute | `extruded_cutout.py:_add_warning_property` |
| Cutout or drill hole without tape length | `Length` from the measured piece. On a bent piece the saved `Length` stays | `extruded_cutout.py:restore_cut_length` |
| Cutout or drill hole saved without the GUI | its view provider, shown or hidden as saved, when opened in the GUI | `view_restore.py:restore_view` |
| Cutout with a local `CustomProfile` link | turned into a global link | `_utils.py:restore_custom_profile_link` |
| Drill hole without centers | `CenterAlong`, `CenterAcross` = `False` | `drill_hole.py:_add_center_properties` |
| Drill hole of 1.5.0 (`Count`, `Pitch`) | `AlongForwardCount = Count - 1`, `AlongForwardPitch = Pitch`, expressions moved, old properties removed | `_migrate_count_pitch` |
| Drill hole without `ReferenceAnchor` / `ReferenceSide` | read from the profile and the shape as saved | `DrillHole.onDocumentRestored` |

## Findings

- `DrillHole.onDocumentRestored` replaces `ExtrudedCutout.onDocumentRestored` and does not call it. The `CutType`
  enumeration upgrade and `restore_custom_profile_link` therefore never run for drill holes.
  > Inferred: a drill hole saved with a local `CustomProfile` link keeps a local link after it is opened, while the
  > cutouts and trims of the same document get a global one.
- An empty pattern (`HoleAtPoint` off, every count `0`) is a valid property state. It puts the drill hole in error on
  recompute (`pattern_positions`: "Drill Hole: no hole to drill. …"). The panel shows the message, while the property
  editor accepts it without a check.
- The cutout pattern needs a wall face. On an end face, copies fail the recompute
  (`path_direction`: "… the face is square to the profile axis …"). The guided panel refuses end faces, but the direct
  face + sketch path does not ([README findings](README.md#findings)).
