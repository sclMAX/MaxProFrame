---
title: Profiles — flows
owner: sclMAX
sources:
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/c_profile.py
  - freecad/maxproframe/_utils.py
verified: a65d5221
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
        P->>P: _profile_keys, group edges into pieces
        opt family is Custom Profile
            P->>L: get_or_import_section_sketch
            L-->>D: section sketch, new ones recorded as session imports
        end
        P->>D: build_profile, addObject, MapMode NormalToEdge
        P->>R: Profile(obj, form values) and view provider
        P->>D: recompute new and changed previews, remove those of dropped or regrouped edges
        P-->>U: label_errors, why a preview is in error
    end
    alt OK without path edges and length 0
        P-->>U: text in the panel, which stays open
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
            P->>P: _resume when the panel is still open
        end
    else Cancel
        P->>D: abortTransaction, remove session-imported sketches
    else task form destroyed without OK or Cancel
        P->>D: abort if last undo is Add Profile, remove previews and unreferenced session sketches
    end
```

Notes, grounded in `create_profiles_tool.py:CreateProfileTaskPanel`:

- **What counts as a path.** A whole sketch, 2D object, `ParametricLine` or wire-only shape counts with all its edges. A face picked on a sketch counts as its whole outline. Parts, Bodies, groups, solids and the session's own previews picked whole give no edges (`_selection_edges`, `_path_selections`, `_ignored_selections`). Only straight edges and open circular arcs are kept (`_followable`). Clicking a preview activates its row instead of creating a profile on it (`_canvas_pick`).
- **One bent piece or one piece per edge.** The **Curved path** choice shows only while the selection holds a tangent chain with an arc (`_piece_mode_row`, `_profile_keys`). **One bent piece** is the default, and OK saves the choice (`Default One Piece`). A bent piece is one row, one preview and one set of values. A click on any of its edges acts on the whole piece (`_key_of`). The rules that group the edges are in [bent pieces](README.md#bent-pieces).
- **Regrouping.** Picking or removing an edge, or changing the choice, can group the edges in other pieces. A new piece takes the values of the row being edited when that row held one of its edges, else those of the first row that did (`_list_pieces`).
- **What recomputes.** `proceed` recomputes only the previews that are touched or in error, then clears their touched mark, so that later recomputes do not make them again. A preview moved into or out of the Part of its path is touched. A changed value is set on all the selected rows first, with one recompute per document at the end (`on_input_changed`, `update_profile(recompute=False)`).
- **Per-row values.** Each edge or bent piece keeps its own placement (`_edge_properties`: rotation, anchor, mirrors, pre-extend, offsets, and `bend_k_factor`) and section (`_edge_sections`). A new edge copies the active row's values or the form (`_list_pieces`), but not the K-factor: a piece with none of its edges in an earlier row starts at 0.5. An edit changes only the selected rows and only the edited property (`on_input_changed`); one of the K-factor, only those that are bent (`_is_bent`).
- **Container.** With "Create a Part", each path (or its Body) and its profiles move into `_part_for_source`. Switching back to "In place" returns the moved members and deletes the session Part once empty (`_place_previews_in_place`).
- **Naming.** The internal `Name` is built from prefix, sketch and family and never holds the size. The `Label` adds the size and follows later size changes (`_profile_names`, `_sync_profile_label`).
- **Saved defaults.** On OK, the material, family, size, naming flags, fillet, mirrors, pre-extend, container, anchor, rotation and combined bevel are written to the preference group (`accept`). So is the **Curved path** choice. The keys are listed in [config](../../operations/config.md).
- **No retries.** A failure aborts the whole session transaction. Nothing is committed partially (`_finalize_accept`).

### What the panel says

Notices about the selection are shown under the edge list (`_update_placement_guidance`, `label_ignored_selection`). They do not stop OK:

| Notice | When |
|---|---|
| `Ignored <name>: select a sketch, wire or specific edges.` | A Part, Body, group or solid is selected whole |
| `Curved edges are skipped: <name> <edge>` | A picked edge is neither straight nor an open circular arc |
| `Split into separate pieces at sharp corners: <name> <edges>` | A bent piece ends at a corner (`Split` of kind `corner`) |
| `Split into separate pieces where more than one edge continues the path: <name> <edges>` | A bent piece ends at a fork (`fork`) |
| `Separate pieces where edges nearly meet or are nearly tangent: <name> <edges>` | Edges are past the joining limits, but close to them (`near`) |

The three split notices show only in **One bent piece** mode. `make_profile` puts the same splits, with their coordinates, in its `warnings` list (`profile_factory.py:_split_warning`).

Errors are shown in orange under **Placement** (`label_errors`):

- One line per profile in error, the first three (`error_messages.py:MAX_SHOWN`) and then `<n> more in error`. They stay until the profiles are valid. The Edit panel does the same with its profile.
- `Select Edges or set Length to create a profile` after OK with nothing to make.
- `Failed to create profile: <error>` after an OK that failed.

With no panel open, FreeCAD itself notifies the profiles a recompute leaves in error. The texts of the errors are in [errors](../../operations/errors.md).

## Create profiles from a script

```mermaid
sequenceDiagram
    autonumber
    actor S as Script or agent
    participant F as profile_factory.make_profile
    participant L as Libraries
    participant C as profile_chain
    participant B as build_profile
    participant D as FreeCAD document
    S->>F: edges, family, size or dims
    opt no dims
        F->>L: LibraryManager.get_all_profiles
    end
    F->>F: check section, alignment, numbers, parent, edges
    alt an input is not valid
        F-->>S: ValueError, nothing created
    else valid
        F->>C: group_edges per path object, apart when one_piece is False
        loop each piece
            F->>B: build_profile
            B->>D: addObject, place in group, Profile proxy
        end
        alt exception
            F->>D: remove every profile of the call
            F-->>S: the exception
        else made
            F-->>S: profiles, splits in warnings
        end
    end
```

`make_profile` opens no transaction and does not recompute: the caller owns both. A chain cannot be checked against its section before that recompute, so a radius too small for the section shows as a profile in error, not as an exception. Custom sections from a library need the Create panel. The arguments are in [scripting](../../scripting.md#profiles-and-catalog-profile_factory).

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
            E-->>U: label_errors, why the profile is in error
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
- **Bent pieces.** The panel edits the section and the placement of a bent piece like those of a straight one. It has no control for its path or for the **Curved path** choice. The **K-factor** field shows for them, with its calculator, and takes an expression (`BOUND_FIELDS`). `BendKFactor` is written only when the field was changed and no expression drives it (`update_profile`). After each recompute **Length** shows `ProfileLength` (`proceed`).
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
    R->>R: bent_path, read the edges of Target
    alt validation fails or the bent path is broken
        R-->>D: ValueError, object invalid, previous shape kept
    else straight
        R->>R: ProfileLength from Target edge plus OffsetA and OffsetB
        R->>R: ApproxWeight and Price from length
        R->>G: section face for Family, anchor shift applied
        R->>R: mirror, extrude along Z, cut bevels with rotated boxes
        R->>R: remove bend properties, turn the section if welded to a bend
    else bent
        R->>G: section face for Family, anchor shift applied, mirror
        R->>R: bending_roll, section to the plane of the first bend
        R->>R: _bent_shape, sweep each run, check, sew one solid
        break the section or the path does not allow it
            R-->>D: ValueError, Placement restored, previous shape kept
        end
        R->>R: ProfileLength, ApproxWeight, Price, bend properties
    end
    opt no error
        R->>R: _update_structure_data, Width Height Length CuttingAngles
        R->>D: restore Placement, positionBySupport
    end
```

A straight profile reads its length from the `Target` edge (`profile.py:target_edge`) inside a broad `try`. When the edge cannot be read, it falls back to `ProfileLength + OffsetA + OffsetB` (`Profile.execute`; see [finding 13](states.md#findings)). A zero length gives a flat face instead of a solid. For `Custom Profile`, the face's own transform is baked in first.

How a bent profile is made (`Profile._bent_shape`):

1. `profile_chain.py:chain_runs` turns the edges into runs, each one straight or bent, from end A to end B. `_joined` spreads the rounding of the drawing over them, so the runs meet exactly.
2. Each run is checked against the section and the offsets, and `profile_chain.py:overlap` looks for a path that goes through itself. The hollow of a tube counts as material there. What the K-factor adds to each bend (`Run.cut_gain`) goes only into the two lengths returned; one that leaves nothing of a bend to cut is refused.
3. A beveled end is cut as a straight bar along its last straight run (`bent_axis.py:bent_ends`, `Profile._beveled_ends`).
4. The side faces of all the runs and the two ends are sewn into one solid (`_swept_solid`). They are not fused, because a fusion of faces that only touch may never end. A closed piece has no end faces.
5. The volume must match that of the straight bar, and faces and edges are named by their order only, so their names stay the same across recomputes (`_by_order`).

## Document open

`Profile.onDocumentRestored` runs the restore steps listed in [states](states.md#document-restore-migrations). `ViewProviderProfile.attach` builds the A/B end markers and registers a selection observer. The markers are shown while the profile is selected (`addSelection`, `clearSelection`). On a bent profile they sit at the ends of its path, offsets included, and the line between them follows the bends (`_updatePoints`). Errors while updating them print "Can't update profile … maybe linked to a migration" (`updateData`).

See also: [README](README.md) · [Data](data.md) · [States](states.md)
