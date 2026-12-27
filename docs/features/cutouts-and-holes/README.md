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
verified: 0e7f30c
status: current
---

# Cutouts and holes

A **cutout** removes material from one planar face of a piece, and a **drill hole** drills round holes in one. Each is a
parametric `Part::FeaturePython` object that sits on top of the piece it cuts (its `baseObject`) and recomputes when that
piece changes. The piece can be a profile, a trim, another cutout or drill hole, or a tube of a Folded Bar. The two
commands sit in the `MaxProFrame` toolbar (`freecad/maxproframe/init_gui.py`, `toolbox_maxproframe`):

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
| `face_problem` / `face_at` | Refuse what is not a profile, trim or cutout, an element that is not a face, a non-planar face, or an end face. A click on a Folded Bar stands for the tube face under the click. | `create_extruded_cutout_tool.py:face_problem`, `face_at` |
| `make_cutout_sketch` | `Sketcher::SketchObject` named `<Name>_Sketch`, placed in the container of the piece, attached `FlatFace` to the face (on a bent piece `FrenetTN` to the path edge of the bend next to it, so it goes with its run whatever is cut at the ends), with the face outline as external geometry. | `create_extruded_cutout_tool.py:make_cutout_sketch`, `face_outline` |
| `make_extruded_cutout` | `Part::FeaturePython` named `<Name>_Ex` with `Part::AttachExtensionPython`, placed in the container of the piece before it links to anything. | `create_extruded_cutout_tool.py:make_extruded_cutout` |
| `_DepthAfterSketch` | GUI document observer: when the sketch leaves edit mode (`slotResetEdit`), it opens the depth panel once and stops listening. | `create_extruded_cutout_tool.py:_DepthAfterSketch` |
| `CreateExtrudedCutoutTaskPanel` | Cut type, depth and pattern of a cutout, previewed live inside the transaction `Edit Cutout`. **Edit sketch** commits the values and comes back after the sketch closes. Cancel on a new cutout offers to delete it together with its sketch. | `create_extruded_cutout_tool.py:CreateExtrudedCutoutTaskPanel` |
| `ExtrudedCutout` | Proxy: properties, `execute` (faces from the closed wires of the sketch, pattern offsets, cut), copy of the profile data, migrations on open. | `freecad/maxproframe/extruded_cutout.py:ExtrudedCutout` |
| `cut_tools` | Builds the cutting solid for each cut type. `One wall` measures the wall under each region (`one_wall_depth`, `_material_along`). | `extruded_cutout.py:cut_tools`, `one_wall_depth`, `wall_thickness` |
| `DrillHoleCommand` / `DrillHoleTaskPanel` | Face and marker picks, offsets, diameter, pattern, cut type. Live preview inside `Create Drill Hole` / `Edit Drill Hole`. **Apply and continue** while creating. Draws the markers as a Coin overlay and hit-tests clicks on them. | `create_drill_hole_tool.py:DrillHoleTaskPanel` |
| `make_drill_hole` | `Part::FeaturePython` named `<Name>_Dh` with `Part::AttachExtensionPython`, placed in the container of the piece. | `drill_hole.py:make_drill_hole` |
| `DrillHole` | Subclass of `ExtrudedCutout` without a sketch. Reference snapshot and its resolution, hole centers, grid pattern, `execute`. On a bent piece the run of the face is laid out as a straight bar and the holes are carried back. | `freecad/maxproframe/drill_hole.py:DrillHole`, `freecad/maxproframe/bent_axis.py:BentAxis` |
| `ViewProviderExtrudedCutout` / `ViewProviderDrillHole` | Claim and hide the base (and the sketch of a cutout). On delete they show it again, unless a Folded Bar folds it (`release_piece`). Icons `cutout-hole.svg` and `drill-hole.svg`. | `extruded_cutout.py:ViewProviderExtrudedCutout`, `drill_hole.py:ViewProviderDrillHole` |
| `RecomputeGate` | Holds clicks, previews and buttons that arrive while the Drill Hole panel recomputes. Documented in [recompute and observers](../recompute-and-observers/README.md). | `freecad/maxproframe/recompute_gate.py:RecomputeGate` |

The depth panel does not use `RecomputeGate`. It has its own guard: `_recomputing` and `_pending` loop until the last
value has been previewed, and `_deferred` runs an OK or Cancel that arrived during a recompute once the recompute ends
(`CreateExtrudedCutoutTaskPanel._apply`, `_defer`).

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
  `create_end_miter_tool.py:_failures`), [folded bars](../folded-bars/README.md) (`folded_bar.py:segment_at`,
  `bar_tips`, `release_piece`, `straight_part_message`), [recompute and observers](../recompute-and-observers/README.md)
  (`RecomputeGate`, `observers.py:PIECE_LINKS`, which has a Folded Bar fold a new cutout or drill hole),
  `ff_tools.py:place_in_container_of`, `expression_fields.py:bind` (Fx on the panel fields).
- Used by: [joints](../joints/README.md) (Interlock pieces subclass `ExtrudedCutout`, `create_interlock_tool.py`
  reuses `_button_id`, `_click_point`, and `tab_interlock.py` reuses `_on_plane`, `_element`, `_show_unless_built_on`),
  [profile pattern](../profile-pattern/README.md) (`profile_pattern.py:newest_piece` uses `drill_hole._builds_on`),
  [output](../output/README.md) (BOM column "Drill/Cutout" from `Cutout`, piece table, ID grouping in
  `populate_ids.py`).
- Configuration: `Drill Hole Auto Preview` and `Drill Hole Diameter` (see [config](../../operations/config.md)).
- Errors: messages are listed in [errors](../../operations/errors.md), section "Cutouts and holes".

## Findings

- **Shortcut in the tutorial.** `docs/tutorial.md` ("Cutout / Hole", first line) gives the shortcut `E, C`. The code
  registers `M, H` (`create_extruded_cutout_tool.py:AddExtrudedCutoutCommandClass.GetResources`). S2 keeps the
  tutorial as it is, so the fix is the owner's call.
- **Error surface in errors.md.** `docs/operations/errors.md` (row "`Cutout / Hole: no face to cut.` / `… no longer has
  the face …`") says the error shows as "`Error: …` in the Report view (`ExtrudedCutout.execute`)". The code calls
  `cut_face` *before* the `try` that prints `Error: …`, with the comment "Out of the try too", so the exception escapes
  `execute` and the object fails its recompute. The panel does not warn either: `pattern_extents` turns that exception
  into `None`. See [flows](flows.md#cutout-recompute).
- **The direct path skips the face checks.** `_create_from_selection` never calls `face_problem` or
  `trimmed_body_problem`. A preselected end face, a curved face, or a face of an object that is not a profile is
  accepted. See [flows](flows.md#cutout-from-a-preselected-face-and-sketch).
  > Inferred: with a non-profile base, `get_profile_from_extrudedcutout` returns `None` and
  > `_update_structure_data` fails on `prof.PID`, so the new cutout is in error.

## Open questions

- Should the direct face-and-sketch path apply `face_problem` like the face panel does? TBD (owner: sclMAX)
- Should `DrillHole.onDocumentRestored` also run the `ExtrudedCutout` migrations (`restore_custom_profile_link`, the
  `CutType` enumeration upgrade)? See [states findings](states.md#findings). TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Errors](../../operations/errors.md) ·
[Config](../../operations/config.md) · [C4 context](../../architecture/c4-context.md) · [Docs map](../../README.md)
