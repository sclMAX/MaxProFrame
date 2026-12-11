---
title: Profiles — flows
owner: sclMAX
sources:
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/c_profile.py
  - freecad/maxproframe/_utils.py
verified: 0e7f30c
status: current
---

# Profiles — flows

User-facing behaviour (what each control does) is in [docs/commands.md](../../commands.md). This page shows the calls behind it. States and guards are in [states](states.md).

## Create profiles from selected edges

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as CreateProfilesCommand
    participant P as CreateProfileTaskPanel
    participant L as Libraries
    participant D as FreeCAD document
    participant R as Profile proxy
    U->>C: MaxProFrame_CreateProfiles
    C->>P: new panel, load_data
    P->>L: LibraryManager.get_all_profiles
    C->>P: Selection.addObserver, Control.showDialog
    P->>D: openTransaction Add Profile
    P->>P: initialize_ui from preferences, update_selection, proceed
    loop each canvas pick or value change
        U->>P: pick edge, Ctrl-click, or edit a field
        P->>P: _canvas_pick, _selection_changed, proceed
        opt family is Custom Profile
            P->>L: get_or_import_section_sketch
            L-->>D: section sketch, new ones recorded as session imports
        end
        P->>D: addObject Part::FeaturePython, MapMode NormalToEdge
        P->>R: Profile(obj, form values) and view provider
        P->>D: recompute previews, remove previews of dropped edges
    end
    alt OK without path edges and length 0
        P-->>U: warning, panel stays open
    else OK
        P->>P: save Default keys to preferences, clean
        opt first custom import while dialog is active
            P->>P: QTimer singleShot 0 to _finalize_accept
        end
        P->>P: _finalize_accept, proceed once more
        alt success
            P->>D: previews opaque grey, commitTransaction, recompute
        else exception
            P-->>U: Failed to create profile with the error
            P->>D: abortTransaction, remove session sketches and previews
        end
    else Cancel
        P->>D: abortTransaction, remove session-imported sketches
    else task form destroyed without OK or Cancel
        P->>D: abort if last undo is Add Profile, remove previews and unreferenced session sketches
    end
```

Notes, grounded in `create_profiles_tool.py:CreateProfileTaskPanel`:

- **What counts as a path.** A whole sketch, 2D object, `ParametricLine` or wire-only shape counts with all its edges. A face picked on a sketch counts as its whole outline. Parts, Bodies, groups, solids and the session's own previews picked whole give no edges (`_selection_edges`, `_path_selections`, `_ignored_selections`). Clicking a preview activates its row instead of creating a profile on it (`_canvas_pick`).
- **Per-edge values.** Each edge keeps its own placement (`_edge_properties`: rotation, anchor, mirrors, pre-extend, offsets) and section (`_edge_sections`). A new edge copies the active edge's values or the form (`_update_placement_guidance`). An edit changes only the selected rows and only the edited property (`on_input_changed`).
- **Container.** With "Create a Part", each path (or its Body) and its profiles move into `_part_for_source`. Switching back to "In place" returns the moved members and deletes the session Part once empty (`_place_previews_in_place`).
- **Naming.** The internal `Name` is built from prefix, sketch and family and never holds the size. The `Label` adds the size and follows later size changes (`_profile_names`, `_sync_profile_label`).
- **Saved defaults.** On OK, the material, family, size, naming flags, fillet, mirrors, pre-extend, container, anchor, rotation and combined bevel are written to the preference group (`accept`). The keys are listed in [config](../../operations/config.md).
- **No retries.** A failure aborts the whole session transaction. Nothing is committed partially (`_finalize_accept`).

## Edit an existing profile

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewProviderProfile
    participant E as EditProfileTaskPanel
    participant L as Libraries
    participant D as FreeCAD document
    participant R as Profile proxy
    U->>V: double-click or Edit, setEdit mode 0
    alt another task dialog is active
        V-->>U: console message, close the active task dialog first
    else no active dialog
        V->>E: new panel, record expressions and values
        E->>L: LibraryManager.get_all_profiles
        V->>E: Control.showDialog
        E->>D: openTransaction Edit Profile
        E->>E: initialize_ui loads the profile, binds fields, Settings disabled
        E->>R: highlight, Transparency 50 and red
        loop each value change
            U->>E: edit a field, family or size
            E->>R: update_profile, set_properties skips expression-driven fields
            E->>R: rewrite family and size parts of the Label, recompute
        end
        alt OK
            E->>R: proceed, restore appearance
            E->>D: commitTransaction, recompute, resetEdit
        else Cancel
            E->>D: abortTransaction
            E->>R: restore expressions and initial values, recompute if changed
            E->>D: resetEdit
        end
    end
```

Notes, grounded in `edit_profile_tool.py:EditProfileTaskPanel`:

- **Catalog unavailable.** When the catalog lacks the saved material, family or size, the combos receive the saved text and the panel still opens (`initialize_ui`).
- **Size change.** A catalog size change clears the expressions on the section fields before refilling them. Fields still driven by an expression show the property value, not the catalog value (`on_size_changed`, `_show_expression_values`).
- **Label rewrite.** The family (spaces written as `_`) and the size are swapped in the `Label` only when they appear there as whole `_`-separated parts; the last match is replaced (`_replace_part_in_label`).
- **Custom profiles.** `ViewProviderCustomProfile.edit` is a no-op, but `setEdit` is inherited, so double-click still opens the panel.

## Recompute of one profile

```mermaid
sequenceDiagram
    autonumber
    participant D as FreeCAD document
    participant R as Profile.execute
    participant G as Section builders
    D->>R: recompute
    R->>R: run_compatibility_migrations
    R->>R: _validate_angle_fillets
    opt Custom Profile
        R->>G: build_custom_section_face(CustomProfile)
    end
    alt validation fails
        R-->>D: ValueError, object invalid, previous shape kept
    else valid
        R->>R: ProfileLength from Target edge plus OffsetA and OffsetB
        R->>R: ApproxWeight and Price from length
        R->>G: section face for Family, anchor shift applied
        R->>R: mirror, extrude along Z, cut bevels with rotated boxes
        R->>R: _update_structure_data, Width Height Length CuttingAngles
        R->>D: restore Placement, positionBySupport
    end
```

`execute` reads the length from the `Target` edge inside a broad `try`. When the edge cannot be read, it falls back to `ProfileLength + OffsetA + OffsetB` (`Profile.execute`). A zero length gives a flat face instead of a solid. For `Custom Profile`, the face's own transform is baked in first.

## Document open

`Profile.onDocumentRestored` runs the restore steps listed in [states](states.md#document-restore-migrations). `ViewProviderProfile.attach` builds the A/B end markers and registers a selection observer. The markers are shown while the profile is selected (`addSelection`, `clearSelection`). Errors while updating them print "Can't update profile … maybe linked to a migration" (`updateData`).

See also: [README](README.md) · [Data](data.md) · [States](states.md)
