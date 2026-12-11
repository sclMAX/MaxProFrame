---
title: Profiles — overview
owner: sclMAX
sources:
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/section_outline.py
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/c_profile.py
  - freecad/maxproframe/extrusions.py
  - freecad/maxproframe/alignment_widget.py
  - freecad/maxproframe/task_panel_widgets.py
  - freecad/maxproframe/expression_fields.py
  - freecad/maxproframe/ui_forms.py
  - freecad/maxproframe/resources/ui/create_profiles*.ui
verified: 0e7f30c
status: current
---

# Profiles

A profile is a straight structural bar (steel, aluminium or a custom section) extruded along one edge of a sketch, wire or parametric line, or along a manual length. It is the base piece that every other MaxProFrame feature cuts, joins, patterns and lists. The class is `freecad/maxproframe/profile.py:Profile`, a `Part::FeaturePython` proxy with `Part::AttachExtensionPython` (`create_profiles_tool.py:CreateProfileTaskPanel.make_profile`).

Main use cases:

- **Create profiles from edges.** Command `MaxProFrame_CreateProfiles` ("Create Profile", shortcut `M, P`) opens a task panel. Each picked edge gets a live preview profile; OK commits them, Cancel discards them (`create_profiles_tool.py:CreateProfilesCommand`, `CreateProfileTaskPanel`).
- **Create a free-standing profile.** No edge selected, and a positive length entered: one profile with no `Target` (`CreateProfileTaskPanel.proceed`, `elif self.form_proxy.sb_length.value() > 0`).
- **Edit a profile.** Double-click or *Edit* opens `EditProfileTaskPanel` on that profile, with live updates and its own transaction (`profile.py:ViewProviderProfile.setEdit`, `edit_profile_tool.py:EditProfileTaskPanel`).
- **Group profiles in a Part.** "Create a Part" places the paths and their profiles in one `App::Part` per session, or reuses the Part that already holds the path (`CreateProfileTaskPanel._part_for_source`).

The user guide for the panel is [docs/commands.md](../../commands.md). Custom sections are covered in [docs/custom-profiles.md](../../custom-profiles.md), and the angle fillet rules in [docs/angle-fillet-validation.md](../../angle-fillet-validation.md). This folder describes how the feature is built. Terms such as *anchor*, *pre-extend* and *catalog family* are defined in the [glossary](../../glossary.md).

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
    end
    subgraph app["FreeCAD App (document objects)"]
        prof["Profile proxy"]
        geo["custom_section_geometry, c_profile, extrusions"]
    end
    lib["libraries feature: LibraryManager, section_library"]
    prefs["FreeCAD parameters Mod/MaxProFrame"]
    doc["FreeCAD document"]
    cmd --> cpanel
    cpanel --> base
    epanel --> base
    vp -->|"setEdit"| epanel
    base --> widgets
    base --> outline --> prof
    base -->|"catalog, section sketches"| lib
    cpanel -->|"default values"| prefs
    cpanel -->|"addObject, transaction"| doc
    prof --> geo
    doc --> prof
```

| Component | Responsibility | Code |
|---|---|---|
| CreateProfilesCommand | Registers `MaxProFrame_CreateProfiles`; active when a document is open; adds the panel as selection observer and shows it | `create_profiles_tool.py:CreateProfilesCommand` |
| BaseProfileTaskPanel | Shared form (`create_profiles1.ui`, plus `create_profiles2.ui` kept hidden for its controls), catalog combos, section image, alignment preview, `update_profile` (writes the form into a profile through `Profile.set_properties`) | `create_profiles_tool.py:BaseProfileTaskPanel` |
| CreateProfileTaskPanel | Path selection, per-edge placement and section state, preview objects, container placement, OK/Cancel, transaction "Add Profile" | `create_profiles_tool.py:CreateProfileTaskPanel` |
| EditProfileTaskPanel | Loads one profile into the form, binds fields to its properties as expressions, transaction "Edit Profile", label rewrite on family/size change | `edit_profile_tool.py:EditProfileTaskPanel` |
| Profile | Holds the properties (see [data](data.md)), builds the section per family and extrudes it in `execute`, migrates old documents in `onDocumentRestored` | `profile.py:Profile` |
| ViewProviderProfile | Tree icon, A/B end markers shown while selected, opens the edit panel | `profile.py:ViewProviderProfile` |
| ViewProviderCustomProfile | Same as above with the custom-profile icon | `profile.py:ViewProviderCustomProfile` |
| build_section_face | Builds the 2D section from a snapshot of the form, without a document, by calling `Profile.execute(..., _section_only=True)` on a `SimpleNamespace` | `section_outline.py:build_section_face` |
| build_custom_section_face | Validates a custom section source (one connected region, closed, non-crossing contours) and returns its face | `custom_section_geometry.py:build_custom_section_face` |
| build_c_face | Validates and builds the lipped C section | `c_profile.py:build_c_face`, `validate_c_dimensions` |
| V-Slot and T-Slot sections | Fixed aluminium extrusion faces, 20x20 to 20x80 only | `extrusions.py:vslot20x20` … `tslot20x20_one_slot` |
| AlignmentWidget | 2D section preview with nine clickable anchors, rotation, mirrors and the offset marker | `alignment_widget.py:AlignmentWidget` |
| EdgeListWidget | List of edited paths with rotation and mirror badges, multi-selection | `task_panel_widgets.py:EdgeListWidget` |
| expression_fields | Binds spin boxes to profile properties (Fx expressions) and reads or restores expressions | `expression_fields.py:bind`, `expression_of`, `restore_expressions` |
| load_form | Loads the `.ui` forms without the loader resetting translated texts | `ui_forms.py:load_form` |

## Depends on / used by

- **Uses**
  - [Libraries](../libraries/README.md): `LibraryManager.get_all_profiles` fills the material, family and size combos. `get_canonical_family` maps a catalog family to the geometry family. `get_or_import_section_sketch` and `find_existing_section_sketch` bring a custom section sketch into the document (`create_profiles_tool.py:BaseProfileTaskPanel.load_data`, `make_profile`, `update_profile`).
  - [Parametric line](../parametric-line/README.md): a `ParametricLine` object counts as a whole path, so all its edges are used (`create_profiles_tool.py:_is_path_source`).
  - FreeCAD preferences `User parameter:BaseApp/Preferences/Mod/MaxProFrame` (`ff_tools.py:PREFERENCES_PATH`). The panel stores its last values there on OK. The keys are listed in [config](../../operations/config.md).
  - `_utils.py`: `normalize_anchor`, `length_along_normal`, `restore_length`, `add_custom_profile_link`, `restore_custom_profile_link`, `get_readable_cutting_angles`.
- **Used by** (each reads `Profile` objects, detected by duck typing in `_utils.py:is_profile`, which checks `ProfileWidth`, `ProfileHeight` and `ProfileLength`)
  - [Cuts](../cuts/README.md): `trimmed_profile.py`, `create_end_miter_tool.py`, `create_extend_cut_tool.py`, `cut_ends.py`.
  - [Cutouts and holes](../cutouts-and-holes/README.md): `extruded_cutout.py` copies `ProfileWidth`, `ProfileHeight` and `Family`.
  - [Joints](../joints/README.md) (`miter_finger_interlock.py`), [Folded bars](../folded-bars/README.md) (`folded_bar.py`, `folded_chain.py`), [Profile pattern](../profile-pattern/README.md) (`profile_pattern.py`).
  - [Output](../output/README.md): BOM, piece table, balloons, IDs (`create_bom.py`, `piece_table.py`, `create_edit_balloons_tool.py`; `populate_ids.py` writes `PID`).
- **Not used**: the shared observers of [Recompute and observers](../recompute-and-observers/README.md). `Profile` installs none; `ViewProviderProfile.attach` registers itself directly with `Gui.Selection.addObserver`, and `onDelete` removes it.

Errors raised by `Profile.execute` (`ValueError`) surface as FreeCAD's invalid-object status. The catalog is in [errors](../../operations/errors.md).

> Inferred: `best_fit.py` (cut-stock packing, `best_fit_decreasing`) was listed as profile code. It is imported only by `create_bom_tool.py`, so it belongs to [Output](../output/README.md), not to this feature.

## Open questions

- Should `apply()` (Apply button logic) and the `on_changed` method be removed or wired? See the findings in [states](states.md#findings). TBD (owner: sclMAX)
- Is the `bevels_combined` mode (properties `BevelStartCut`, …) still supported? The code marks it `# TODO NOT USED`, and [docs/commands.md](../../commands.md) says "Combined bevels are not shown", yet `cb_combined_bevel` is still passed to `Profile(...)` from the saved preference "Default Centered Bevel". TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Glossary](../../glossary.md) · [Docs map](../../README.md)
