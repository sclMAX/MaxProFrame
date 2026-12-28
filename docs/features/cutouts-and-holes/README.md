---
title: Cutouts and holes — Cutout / Hole, Drill Hole
owner: sclMAX
sources:
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/create_extruded_cutout_tool.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/resources/ui/create_cutout.ui
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/view_restore.py
verified: 8c47f7fd
status: current
---

# Cutouts and holes

A **cutout** removes material from one planar face of a piece, and a **drill hole** drills round holes in one. Each is a
parametric `Part::FeaturePython` object that sits on top of the piece it cuts (its `baseObject`) and recomputes when that
piece changes. The piece can be a profile, a trim, another cutout or drill hole, or a tube of a Folded Bar, straight or
[bent](#on-a-bent-piece). The two commands sit in the `MaxProFrame` toolbar (`freecad/maxproframe/init_gui.py`, `toolbox_maxproframe`):

- **Cutout / Hole** (`MaxProFrame_AddExtrudeCutout`, shortcut `M, H`): the user picks a face, and OK creates a sketch
  on it that already holds the face outline. The user draws closed shapes, then sets the cut type, the depth and an
  optional row of copies along the profile
  (`create_extruded_cutout_tool.py:AddExtrudedCutoutCommandClass`, `extruded_cutout.py:ExtrudedCutout`).
- **Drill Hole** (`MaxProFrame_DrillHole`, shortcut `M, D`): round holes without a sketch. The user picks a face and
  one of its nine reference markers (corners, edge middles, center), then sets the offsets, the diameter, a grid pattern
  and the cut type (`create_drill_hole_tool.py:DrillHoleCommand`, `drill_hole.py:DrillHole`).

Main use cases:

- **Guided cutout**: face panel, then the sketch, then the depth panel (`CutoutTaskPanel`, `_DepthAfterSketch`,
  `CreateExtrudedCutoutTaskPanel`).
- **Cutout from your own sketch**: preselect one face and one sketch, and the cutout is created at once with
  `Through All` (`AddExtrudedCutoutCommandClass._create_from_selection`).
- **Drill holes, one after another**: **Apply and continue** keeps each drill hole in its own Undo step and keeps the
  panel open for the next face (`DrillHoleTaskPanel.apply_and_continue`).
- **Edit**: a double-click opens the same panel on the object (`ViewProviderExtrudedCutout.setEdit`,
  `ViewProviderDrillHole.setEdit`). The tree context menu has **Edit sketch** for a cutout
  (`ViewProviderExtrudedCutout.setupContextMenu`).

The step-by-step user guide is [docs/tutorial.md](../../tutorial.md) (sections "Cutout / Hole" and "Drill Hole"). Terms
are defined in the [glossary](../../glossary.md). This folder covers how the feature is built:
[data](data.md), [states](states.md), [flows](flows.md).

## Components (C4 level 3)

Everything runs inside the FreeCAD process: see [C4 context](../../architecture/c4-context.md).

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI process: MaxProFrame workbench"]
        cmdC["AddExtrudedCutoutCommandClass"]
        face["CutoutTaskPanel"]
        after["_DepthAfterSketch"]
        depth["CreateExtrudedCutoutTaskPanel"]
        cmdD["DrillHoleCommand"]
        drill["DrillHoleTaskPanel"]
        gate["RecomputeGate"]
        vpC["ViewProviderExtrudedCutout"]
        vpD["ViewProviderDrillHole"]
    end
    subgraph model["Document model"]
        mkC["make_extruded_cutout"]
        mkS["make_cutout_sketch"]
        mkD["make_drill_hole"]
        ec["ExtrudedCutout proxy"]
        dh["DrillHole proxy"]
        tools["cut_tools, one_wall_depth"]
        bent["BentAxis (bent pieces)"]
    end
    cmdC --> face
    cmdC -->|"face + sketch preselected"| mkC
    face -->|"OK"| mkS
    face -->|"OK"| mkC
    face -->|"opens sketch"| after
    after -->|"sketch closed"| depth
    cmdD --> drill
    drill --> gate
    drill -->|"preview"| mkD
    mkC --> ec
    mkD --> dh
    dh -->|"subclass of"| ec
    ec --> tools
    ec -->|"bent_path"| bent
    dh -->|"bent_path"| bent
    vpD -->|"subclass of"| vpC
    vpC -->|"setEdit opens"| depth
    vpD -->|"setEdit opens"| drill
    mkS --> sk["Sketcher (FreeCAD)"]
    tools -->|"extrude, common, cut"| occ["FreeCAD Part / OCC (external)"]
```

| Component | Responsibility | Code |
|---|---|---|
| `AddExtrudedCutoutCommandClass` | Opens the face panel, or creates a cutout directly when the selection is one face and one sketch (`_is_face_and_sketch`). Active whenever a document is open. | `create_extruded_cutout_tool.py:AddExtrudedCutoutCommandClass.Activated` |
| `CutoutTaskPanel` | Face picker (form `resources/ui/create_cutout.ui`). Takes the first usable face and explains every other pick. Changes nothing before OK. On OK it creates the sketch and the cutout in one transaction `Create Cutout`, then opens the sketch. | `create_extruded_cutout_tool.py:CutoutTaskPanel` |
| `face_problem` / `face_at` | Refuse what is not a profile, trim or cutout, an element that is not a face, a non-planar face, or an end face. On a bent piece they refuse a curved face, a face across the piece, a piece in error and a Link to a bent piece (`bent_axis.py:bent_path`, `bent_face_problem`). A click on a Folded Bar stands for the tube face under the click. | `create_extruded_cutout_tool.py:face_problem`, `face_at` |
| `make_cutout_sketch` | `Sketcher::SketchObject` named `<Name>_Sketch`, placed in the container of the piece, attached `FlatFace` to the face (on a bent piece `FrenetTN` to the path edge of the bend next to it, so it goes with its run whatever is cut at the ends), with the face outline as external geometry. | `create_extruded_cutout_tool.py:make_cutout_sketch`, `face_outline` |
| `make_extruded_cutout` | `Part::FeaturePython` named `<Name>_Ex` with `Part::AttachExtensionPython`, placed in the container of the piece before it links to anything. It hides the sketch, with or without the GUI (`_utils.py:hide`). Its checks are in [flows](flows.md#checks-of-the-make_-functions). | `create_extruded_cutout_tool.py:make_extruded_cutout` |
| `_DepthAfterSketch` | GUI document observer: when the sketch leaves edit mode (`slotResetEdit`), it opens the depth panel once and stops listening. | `create_extruded_cutout_tool.py:_DepthAfterSketch` |
| `CreateExtrudedCutoutTaskPanel` | Cut type, depth and pattern of a cutout, previewed live inside the transaction `Edit Cutout`. **Edit sketch** commits the values and comes back after the sketch closes. It shows the pattern warnings and `CutoutWarning`, and places again a cutout that a change of its bent piece left in error ([states](states.md#place-on-a-bent-piece)). Cancel on a new cutout offers to delete it together with its sketch. | `create_extruded_cutout_tool.py:CreateExtrudedCutoutTaskPanel` |
| `ExtrudedCutout` | Proxy: properties, `execute` (faces from the closed wires of the sketch, pattern offsets, cut), copy of the profile data, warning when it cuts nothing, migrations on open. | `freecad/maxproframe/extruded_cutout.py:ExtrudedCutout` |
| `cut_tools` | Builds the cutting solid for each cut type. `One wall` measures the wall under each region (`one_wall_depth`, `_material_along`). | `extruded_cutout.py:cut_tools`, `one_wall_depth`, `wall_thickness` |
| `DrillHoleCommand` / `DrillHoleTaskPanel` | Face and marker picks, offsets, diameter, pattern, cut type. Live preview inside `Create Drill Hole` / `Edit Drill Hole`. **Apply and continue** while creating. Draws the markers as a Coin overlay and hit-tests clicks on them. | `create_drill_hole_tool.py:DrillHoleTaskPanel` |
| `make_drill_hole` | `Part::FeaturePython` named `<Name>_Dh` with `Part::AttachExtensionPython`, placed in the container of the piece. Its checks are in [flows](flows.md#checks-of-the-make_-functions). | `drill_hole.py:make_drill_hole` |
| `DrillHole` | Subclass of `ExtrudedCutout` without a sketch. Reference snapshot and its resolution, hole centers, grid pattern, `execute`. On a bent piece the run of the face is laid out as a straight bar and the holes are carried back. | `freecad/maxproframe/drill_hole.py:DrillHole`, `freecad/maxproframe/bent_axis.py:BentAxis` |
| `ViewProviderExtrudedCutout` / `ViewProviderDrillHole` | Claim and hide the base (and the sketch of a cutout). On delete they show it again, unless a Folded Bar folds it (`release_piece`). Icons `cutout-hole.svg` and `drill-hole.svg`. An object saved without the GUI gets its view provider when it opens in the GUI (`view_restore.py:restore_view`). | `extruded_cutout.py:ViewProviderExtrudedCutout`, `drill_hole.py:ViewProviderDrillHole` |
| `RecomputeGate` | Holds clicks, previews and buttons that arrive while the Drill Hole panel recomputes. Documented in [recompute and observers](../recompute-and-observers/README.md). | `freecad/maxproframe/recompute_gate.py:RecomputeGate` |

The depth panel does not use `RecomputeGate`. It has its own guard: `_recomputing` and `_pending` loop until the last
value has been previewed, and `_deferred` runs an OK or Cancel that arrived during a recompute once the recompute ends
(`CreateExtrudedCutoutTaskPanel._apply`, `_defer`).

### On a bent piece

A bent piece is one profile made over an arc, or over lines and arcs: see [profiles](../profiles/README.md). Its path is
a row of **runs**, each one straight or a bend (`bent_axis.py:BentAxis`, `Stretch`). `bent_axis.py:bent_path` gives that
path, or `None` for a straight piece, to which none of this applies.

- **Where.** Only on the flat sides of the straights and of the bends, a bend's being the ones square to its axis
  (`bent_axis.py:BentAxis.locate_face`, `bent_side`). Curved faces and faces across the piece are refused.
- **Distances along** are measured on the neutral axis, the line through the centroid of the section
  (`bent_axis.py:Stretch`). `Stretch.lay` lays a run out as a straight bar along Z and `Stretch.place` carries a point
  back.
- **Drill holes** are placed on that straight bar and carried back, so offsets and pitches follow the bend. Every hole
  stays in the run its reference is in. A hole whose center is past the end of the run is an error
  (`drill_hole.py:DrillHole.bent_centers`).
- **Cutouts** cut the sketch where it was drawn, straight in from the face and parallel to it
  (`extruded_cutout.py:_bent_regions`). The copies of a pattern are carried along the run the sketch is in, and turn with
  a bend. With a pattern, all the shapes must be in one run, and a copy with its middle past the end of the run is an
  error (`_bent_cut`).
- **Through All** goes to the far side of the section and no farther, "as another leg of the piece may be right behind
  it" (`extruded_cutout.py:bent_depth`). `Distance` and `One wall` work as on a straight piece.
- **When the path changes** its lengths, radii or angles, the object follows. When it has other straights and bends, the
  object is in error until the user places it again: see [states](states.md#place-on-a-bent-piece).

### When something cuts nothing

| What cuts nothing | Cutout, straight piece | Cutout, bent piece | Drill hole, any piece |
|---|---|---|---|
| All of it | valid, `CutoutWarning` | in error | in error (`drill_hole.py:_drills_nothing`) |
| Some copies of the pattern | valid, `CutoutWarning` | valid, no warning (see [Findings](#findings)) | valid, `ReferenceWarning` (`drill_hole.py:_idle_warning`) |

`extruded_cutout.py:cuts_nothing` and `idle_tools` decide it. A cut that takes something off, even half over an edge, gets
no warning. A sketch with no closed shape gets none either.

### One base class, several pieces

`_utils.py:is_extrudedcutout` recognizes a cutout by its `baseObject` property alone. It is therefore true for drill
holes, and also for the Interlock pieces of [joints](../joints/README.md) (`tab_interlock.py:_InterlockPiece(ExtrudedCutout)`,
`miter_finger_interlock.py:FingerPiece`). Every consumer that walks a piece chain treats them the same way:
`_utils.py:get_profile_from_extrudedcutout`, `get_childrens_from_extrudedcutout`, `piece_stack`,
`create_extend_cut_tool.py:_trim_chain`, `populate_ids.py:profile_source`, `piece_table.py`, `create_bom.py`.

> Inferred: `DrillHole` subclasses `ExtrudedCutout` so that the cut list, the IDs and the trims accept it with no
> special case. The module docstring says so ("so the cut list, the IDs and the trims treat it as one",
> `drill_hole.py`).

## Depends on / used by

- Uses: [profiles](../profiles/README.md) (the profile at the bottom of the chain supplies `PID`, `Family`, size,
  material, `ApproxWeight`, `Price`, and its local Z gives the "along" direction: `profile_path_direction`,
  `drill_hole.py:_profile_axis`, `profile.py:section_shift`), [cuts](../cuts/README.md) (a cutout can sit on a trim,
  and `CuttingAngleA/B` come from the trims under it: `_utils.py:readable_trimmed_cutting_angles`; the panels
  reuse `create_extend_cut_tool.py:piece_problem`, `_selected_items`, `show_panel` and
  `error_messages.py:failures`, imported as `_failures`), [folded bars](../folded-bars/README.md) (`folded_bar.py:segment_at`,
  `bar_tips`, `release_piece`, `straight_part_message`), [recompute and observers](../recompute-and-observers/README.md)
  (`RecomputeGate`, `observers.py:PIECE_LINKS`, which has a Folded Bar fold a new cutout or drill hole),
  `ff_tools.py:place_in_container_of`, `expression_fields.py:bind` (Fx on the panel fields),
  `error_messages.py:bring_into_sight` (scrolls a panel to a new message), `bent_axis.py:bent_path` and
  `profile_chain.py:is_bent` (bent pieces).
- Used by: [joints](../joints/README.md) (Interlock pieces subclass `ExtrudedCutout`, `create_interlock_tool.py`
  reuses `_button_id`, `_click_point`, and `tab_interlock.py` reuses `_on_plane`, `_element`, `_show_unless_built_on`),
  [profile pattern](../profile-pattern/README.md) (`profile_pattern.py:newest_piece` uses `drill_hole._builds_on`),
  [output](../output/README.md) (BOM column "Drill/Cutout" from `Cutout`, piece table, ID grouping in
  `populate_ids.py`), `describe.py:describe` (the `holes` and `cutouts` of a piece, with their run and distance on a bent
  one: `_hole_place`, `_cutout_place`), `view_restore.py:replaced` (uses `drill_hole._builds_on`).
- Configuration: `Drill Hole Auto Preview` and `Drill Hole Diameter` (see [config](../../operations/config.md)).
- Errors: messages are listed in [errors](../../operations/errors.md), section "Cutouts and holes".

## Findings

- **Shortcut in the tutorial.** `docs/tutorial.md` ("Cutout / Hole", first line) gives the shortcut `E, C`. The code
  registers `M, H` (`create_extruded_cutout_tool.py:AddExtrudedCutoutCommandClass.GetResources`). S2 keeps the
  tutorial as it is, so the fix is the owner's call.
- **The depth panel cannot open on a cutout whose face is gone.** `CreateExtrudedCutoutTaskPanel._moved` calls
  `extruded_cutout.py:cutout_moved`, which calls `cut_face`. When the face is gone, `cut_face` raises
  `FrameForgeException`, which derives from `BaseException` (`frameforge_exceptions.py`). `_moved` catches only
  `Exception`, so the error leaves `__init__` after `openTransaction("Edit Cutout")`: no panel, and the transaction stays
  open.
  > Inferred: read in the code, not run.
- **The depth panel does not say why a cutout of a straight piece is in error.** `_show_pattern` shows
  `getStatusString()` only when the piece is bent. On a straight one it shows the message of a pattern on an end face,
  but not a missing face (`pattern_extents` turns it into `None`) nor more than 1000 cutouts (`pattern_offsets` is not
  called there). OK then commits a cutout in error, as `accept` never checks it.
- **A pattern on a bent piece does not tell which copies cut nothing.** `_cut` joins all the copies in one tool there
  and only notices when none of them cuts. Drill holes on a bent piece do warn.
- **The depth panel does not scroll to a warning it opens with.** The text is set while the form is built, before it is
  in the scroll area, and the panel is shown with `Gui.Control.showDialog`, not with
  `create_extend_cut_tool.py:show_panel`, which calls `bring_into_sight`.
  > Inferred: read in the code, not run.
- **The direct path skips the face checks on a straight piece.** `_create_from_selection` never calls `face_problem` or
  `piece_problem`; `_refuse_bend` covers bent pieces only. A preselected end face, a curved face, or a face of an object
  that is not a profile is accepted. See [flows](flows.md#cutout-from-a-preselected-face-and-sketch).
  > Inferred: with a non-profile base, `get_profile_from_extrudedcutout` returns `None` and
  > `_update_structure_data` fails on `prof.PID`, so the new cutout is in error.

## Open questions

- Should the direct face-and-sketch path apply `face_problem` on a straight piece like the face panel does? On a bent one
  it already refuses the same faces (`_refuse_bend`). TBD (owner: sclMAX)
- Should a cutout pattern on a bent piece warn of the copies that cut nothing, as drill holes do? TBD (owner: sclMAX)
- Should `DrillHole.onDocumentRestored` also run the `ExtrudedCutout` migrations (`restore_custom_profile_link`, the
  `CutType` enumeration upgrade)? See [states findings](states.md#findings). TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Errors](../../operations/errors.md) ·
[Config](../../operations/config.md) · [C4 context](../../architecture/c4-context.md) · [Docs map](../../README.md)
