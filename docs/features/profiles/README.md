---
title: Profiles — overview
owner: sclMAX
sources:
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/section_outline.py
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/c_profile.py
  - freecad/maxproframe/extrusions.py
  - freecad/maxproframe/alignment_widget.py
  - freecad/maxproframe/task_panel_widgets.py
  - freecad/maxproframe/expression_fields.py
  - freecad/maxproframe/user_units.py
  - freecad/maxproframe/ui_forms.py
  - freecad/maxproframe/resources/ui/create_profiles*.ui
verified: 5027b899
status: current
---

# Profiles

A profile is a structural bar (steel, aluminium or a custom section) made along a path of a sketch, wire or parametric line, or along a manual length. On a straight edge it is extruded. On a circular arc, or on a chain of straight edges and arcs joined tangent, it is one [bent piece](#bent-pieces). It is the base piece that every other MaxProFrame feature cuts, joins, patterns and lists. The class is `freecad/maxproframe/profile.py:Profile`, a `Part::FeaturePython` proxy with `Part::AttachExtensionPython` (`profile_factory.py:build_profile`).

Main use cases:

- **Create profiles from edges.** Command `MaxProFrame_CreateProfiles` ("Create Profile", shortcut `M, P`) opens a task panel. Each picked edge, or each bent piece, gets a live preview profile; OK commits them, Cancel discards them (`create_profiles_tool.py:CreateProfilesCommand`, `CreateProfileTaskPanel`). A bent piece also has a K-factor, with a calculator.
- **Create a free-standing profile.** No edge selected, and a positive length entered: one profile with no `Target` (`CreateProfileTaskPanel.proceed`, `elif self.form_proxy.sb_length.value() > 0`).
- **Create profiles from a script or an agent.** `profile_factory.py:make_profile` makes the same profiles without the GUI, and `find_profiles` lists the catalog. The API is in [scripting](../../scripting.md#profiles-and-catalog-profile_factory).
- **Edit a profile.** Double-click or *Edit* opens `EditProfileTaskPanel` on that profile, with live updates and its own transaction, the K-factor of a bent one included (`profile.py:ViewProviderProfile.setEdit`, `edit_profile_tool.py:EditProfileTaskPanel`).
- **Group profiles in a Part.** "Create a Part" places the paths and their profiles in one `App::Part` per session, or reuses the Part that already holds the path (`CreateProfileTaskPanel._part_for_source`).

The user guide for the panel is [docs/commands.md](../../commands.md), and the tutorial has a [bent pieces](../../tutorial.md#bent-pieces) chapter. Custom sections are covered in [docs/custom-profiles.md](../../custom-profiles.md), and the angle fillet rules in [docs/angle-fillet-validation.md](../../angle-fillet-validation.md). This folder describes how the feature is built. Terms such as *anchor*, *pre-extend* and *catalog family* are defined in the [glossary](../../glossary.md).

## Bent pieces

A bent piece is one `Profile`, not a new class. Its `Target` lists the edges of its path, and `Profile.execute` sweeps the section along them.

- **What can be followed.** Straight edges with two ends and open circular arcs (`_utils.py:is_profile_path`). Whole circles, ellipses and splines cannot.
- **Which edges make one piece.** `profile_chain.py:group_edges` joins edges of one object whose ends meet within 0.01 mm (`JOIN_GAP`) and are tangent within 0.05 degrees (`JOIN_KINK`). A chain with at least one arc is one `Piece`. A chain of straight edges only stays one profile per edge.
- **Where a piece ends.** At a sharp corner, and where more than one edge continues it tangent. Edges past the joining limits but up to 1 mm apart (`NEAR_GAP`) or 1 degree out of tangent (`NEAR_KINK`) stay apart too. Each such point is a `Split` of kind `corner`, `fork` or `near`.
- **Ends A and B.** End A is the end of the chain with the greatest x, then y, then z, whatever the order or sense of the edges. On a single arc, end A is the end of the arc and end B its start (`profile.py:bent_path`). A closed chain has one joint, in the middle of its longest straight edge, or between two arcs when it has no straight edge.
- **One piece per edge.** The other mode makes a profile per straight edge and per arc, to weld them. `profile_chain.py:apart` gives each one the path it belongs to (`BendEdge`), so its section matches that of the bent piece at the joints. An arc is bent in both modes.
- **Neutral axis.** Lengths, radii and the offsets `OffsetA` and `OffsetB` are measured on the axis through the centroid of the section (`Profile._bent_shape`). A K-factor of the piece corrects the length to cut, 0.5 being that axis ([ADR 0014](../../adr/0014-the-k-factor-of-a-bent-piece-comes-from-the-shop.md)).
- **Bending plane.** The section lies on the plane of the first bend, whatever the tilt of the sketch. `profile.py:bending_roll` turns its attachment by `BendRoll` for that. A straight profile stays upright, as FreeCAD attaches it.

The properties are in [data](data.md#group-bend), the errors and the changes between straight and bent in [states](states.md#straight-and-bent), and the recompute in [flows](flows.md#recompute-of-one-profile).

What the other tools do with a bent piece is described by each feature: [cuts](../cuts/README.md), [cutouts and holes](../cutouts-and-holes/README.md), [output](../output/README.md). They share two helpers of this feature: `bent_axis.py:BentAxis` (where a point or a face is along the piece) and the refusals of `profile_chain.py` (`bent_problem`, `chain_problem`, `miter_problem`).

## Components (C4 level 3)

The whole workbench runs inside the FreeCAD process: see [C4 context](../../architecture/c4-context.md).

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI (workbench code)"]
        cmd["CreateProfilesCommand"]
        base["BaseProfileTaskPanel"]
        cpanel["CreateProfileTaskPanel"]
        epanel["EditProfileTaskPanel"]
        vp["ViewProviderProfile / ViewProviderCustomProfile"]
        widgets["AlignmentWidget, EdgeListWidget, expression_fields"]
        outline["section_outline.build_section_face"]
        errs["error_messages"]
    end
    subgraph app["FreeCAD App (document objects)"]
        prof["Profile proxy"]
        geo["custom_section_geometry, c_profile, extrusions"]
        factory["profile_factory: make_profile, build_profile"]
        chain["profile_chain: group_edges, chain_runs"]
        axis["bent_axis: bent_ends, BentAxis"]
    end
    lib["libraries feature: LibraryManager, section_library"]
    prefs["FreeCAD parameters Mod/MaxProFrame"]
    doc["FreeCAD document"]
    cmd --> cpanel
    cpanel --> base
    epanel --> base
    vp -->|"setEdit"| epanel
    base --> widgets
    base --> errs
    base --> outline --> prof
    base -->|"catalog, section sketches"| lib
    cpanel -->|"default values"| prefs
    cpanel -->|"transaction"| doc
    cpanel -->|"group_edges, apart"| chain
    cpanel -->|"build_profile"| factory
    factory --> chain
    factory -->|"addObject"| doc
    factory --> prof
    prof --> geo
    prof --> chain
    prof --> axis
    doc --> prof
```

| Component | Responsibility | Code |
|---|---|---|
| CreateProfilesCommand | Registers `MaxProFrame_CreateProfiles`; active when a document is open; adds the panel as selection observer and shows it | `create_profiles_tool.py:CreateProfilesCommand` |
| BaseProfileTaskPanel | Shared form (`create_profiles1.ui`, plus `create_profiles2.ui` kept hidden for its controls), catalog combos, section image, alignment preview, the K-factor field with its calculator (`_bend_k_row`, `_calculated_k`, from `profile_chain.py:Run.measured_k`), `update_profile` (writes the form into a profile through `Profile.set_properties`) | `create_profiles_tool.py:BaseProfileTaskPanel` |
| CreateProfileTaskPanel | Path selection, choice between one bent piece and one piece per edge, placement and section state per row, previews, container placement, OK/Cancel, transaction "Add Profile" | `create_profiles_tool.py:CreateProfileTaskPanel` |
| EditProfileTaskPanel | Loads one profile into the form, binds fields to its properties as expressions, transaction "Edit Profile", label rewrite on family/size change | `edit_profile_tool.py:EditProfileTaskPanel` |
| Profile | Holds the properties (see [data](data.md)), builds the section per family and extrudes it, or sweeps it along its bends, in `execute`, migrates old documents in `onDocumentRestored` | `profile.py:Profile` |
| profile_factory | Makes profiles without Qt: `build_profile` adds one object from checked values (the panel uses it too), `make_profile` checks its input, groups the edges and makes them all, `find_profiles` lists the catalog | `profile_factory.py:build_profile`, `make_profile`, `find_profiles` |
| profile_chain | Groups picked edges into pieces, follows a chain as runs (straight or bent), tells whether a path overlaps itself, refuses bent pieces for tools that need one straight axis | `profile_chain.py:group_edges`, `apart`, `chain_runs`, `overlap`, `bent_problem` |
| bent_axis | Tells where things are on a bent piece: its two ends as ends of a straight bar, any point or face by its distance from end A, and whether its path is still the same edges | `bent_axis.py:bent_ends`, `BentAxis`, `bent_axis`, `path_marks`, `same_path` |
| error_messages | Shows in a panel why its pieces are in error, and the text of a section that reaches the axis of a bend | `error_messages.py:show_failures`, `tell`, `axis_reached` |
| view_restore | Gives a profile saved without the GUI its view provider, colour and visibility when it opens in the GUI | `view_restore.py:restore_view` |
| ViewProviderProfile | Tree icon, A/B end markers and path line shown while selected, opens the edit panel | `profile.py:ViewProviderProfile` |
| ViewProviderCustomProfile | Same as above with the custom-profile icon | `profile.py:ViewProviderCustomProfile` |
| build_section_face | Builds the 2D section from a snapshot of the form, without a document, by calling `Profile.execute(..., _section_only=True)` on a `SimpleNamespace` | `section_outline.py:build_section_face` |
| build_custom_section_face | Validates a custom section source (one connected region, closed, non-crossing contours) and returns its face | `custom_section_geometry.py:build_custom_section_face` |
| build_c_face | Validates and builds the lipped C section | `c_profile.py:build_c_face`, `validate_c_dimensions` |
| V-Slot and T-Slot sections | Fixed aluminium extrusion faces, 20x20 to 20x80 only | `extrusions.py:vslot20x20` … `tslot20x20_one_slot` |
| AlignmentWidget | 2D section preview with nine clickable anchors, rotation, mirrors and the offset marker | `alignment_widget.py:AlignmentWidget` |
| EdgeListWidget | List of edited paths with rotation and mirror badges, multi-selection | `task_panel_widgets.py:EdgeListWidget` |
| expression_fields | Binds spin boxes to profile properties (Fx expressions), reads or restores expressions, and makes the length fields: their value is in mm, shown in the unit of the user | `expression_fields.py:bind`, `expression_of`, `restore_expressions`, `length_field`, `show_user_unit`, `length_text` |
| user_units | Writes the weight per metre in the unit of the user | `user_units.py:linear_weight_text` |
| load_form | Loads the `.ui` forms without the loader resetting translated texts | `ui_forms.py:load_form` |

## Depends on / used by

- **Uses**
  - [Libraries](../libraries/README.md): `LibraryManager.get_all_profiles` fills the material, family and size combos. `get_canonical_family` maps a catalog family to the geometry family. `get_or_import_section_sketch` and `find_existing_section_sketch` bring a custom section sketch into the document (`create_profiles_tool.py:BaseProfileTaskPanel.load_data`, `CreateProfileTaskPanel.make_profile`, `BaseProfileTaskPanel.update_profile`).
  - [Parametric line](../parametric-line/README.md): a `ParametricLine` object counts as a whole path, so all its edges are used (`profile_factory.py:is_path_source`).
  - [Cuts](../cuts/README.md): `miter_geometry.py:MiterPlane` cuts the miters of a bent end (`profile.py:_bar_maker`), and `miter_geometry.py:path_end` gives the end of a path edge.
  - FreeCAD preferences `User parameter:BaseApp/Preferences/Mod/MaxProFrame` (`ff_tools.py:PREFERENCES_PATH`). The panel stores its last values there on OK. The keys are listed in [config](../../operations/config.md).
  - `_utils.py`: `normalize_anchor`, `length_along_normal`, `restore_length`, `add_custom_profile_link`, `restore_custom_profile_link`, `get_readable_cutting_angles`, `is_profile_path`, `is_circular_arc`, `longest_side`.
- **Used by** (each reads `Profile` objects, detected by duck typing in `_utils.py:is_profile`, which checks `ProfileWidth`, `ProfileHeight` and `ProfileLength`)
  - [Cuts](../cuts/README.md): `trimmed_profile.py`, `create_end_miter_tool.py`, `create_extend_cut_tool.py`, `cut_ends.py`.
  - [Cutouts and holes](../cutouts-and-holes/README.md): `extruded_cutout.py` copies `ProfileWidth`, `ProfileHeight` and `Family`.
  - [Joints](../joints/README.md) (`miter_finger_interlock.py`), [Folded bars](../folded-bars/README.md) (`folded_bar.py`, `folded_chain.py`), [Profile pattern](../profile-pattern/README.md) (`profile_pattern.py`).
  - [Output](../output/README.md): BOM, piece table, balloons, IDs (`create_bom.py`, `piece_table.py`, `create_edit_balloons_tool.py`; `populate_ids.py` writes `PID`).
  - [Scripting](../../scripting.md): `describe.py` reads profiles and their bends, and `agent_tools.py` calls `find_profiles` and `make_profile`.
- **Not used**: the shared observers of [Recompute and observers](../recompute-and-observers/README.md). `Profile` installs none; `ViewProviderProfile.attach` registers itself directly with `Gui.Selection.addObserver`, and `onDelete` removes it. The Create panel registers itself with `App.addDocumentObserver` while it is open, only to refresh the errors it shows after a recompute or an Undo (`CreateProfileTaskPanel.slotRecomputedDocument`).

Errors raised by `Profile.execute` (`ValueError`) surface as FreeCAD's invalid-object status. An open Create or Edit panel shows them too, one line per profile (`error_messages.py:show_failures`). The catalog is in [errors](../../operations/errors.md).

> Inferred: `best_fit.py` (cut-stock packing, `best_fit_decreasing`) was listed as profile code. It is imported only by `create_bom.py` (`best_fit_decreasing`) and `create_bom_tool.py` (`PieceTooLong`), so it belongs to [Output](../output/README.md), not to this feature.

## Open questions

- Should `apply()` (Apply button logic) and the `on_changed` method be removed or wired? See the findings in [states](states.md#findings). TBD (owner: sclMAX)
- Is the `bevels_combined` mode (properties `BevelStartCut`, …) still supported? The code marks it `# TODO NOT USED`, and [docs/commands.md](../../commands.md) says "Combined bevels are not shown", yet `cb_combined_bevel` is still passed to `Profile(...)` from the saved preference "Default Centered Bevel". TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Glossary](../../glossary.md) · [Docs map](../../README.md)
