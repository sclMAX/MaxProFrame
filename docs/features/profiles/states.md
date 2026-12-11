---
title: Profiles — states
owner: sclMAX
sources:
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/_utils.py
verified: 0e7f30c
status: current
---

# Profiles — states

A profile has no status property. Its lifecycle comes from where it stands in the panels' document transactions, from its appearance, and from FreeCAD's recompute status. The Create panel has its own session state, held in private flags. Document restore runs migrations.

## Profile object

```mermaid
stateDiagram-v2
    [*] --> Preview: make_profile inside transaction Add Profile
    Preview --> Preview: input change, update_profile
    Preview --> Discarded: path removed, Cancel, panel closed, finalize error
    Preview --> Committed: OK, _finalize_accept commits
    Committed --> Editing: setEdit mode 0 [no other task dialog]
    Editing --> Committed: OK, commitTransaction
    Editing --> Committed: Cancel, abortTransaction and restore
    Committed --> Invalid: execute raises ValueError
    Invalid --> Committed: valid values, recompute
    Committed --> Committed: document reopened, onDocumentRestored
    Discarded --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Preview | a path edge enters the selection, or a positive manual length | edge not excluded, not seen this pass | `CreateProfileTaskPanel.proceed` → `create_or_update_profile` → `make_profile` (Transparency 80, colour green) |
| Preview | Preview | any value change; for the manual-length profile a name-prefix change re-creates the object (new first, then the old one is removed) | panel not initializing, finalizing or closed | `on_input_changed`, `update_profile`, `create_or_update_profile` |
| Preview | Discarded | the edge's row is removed (X, Ctrl-click) or the path no longer selected | — | `_on_edge_removed`, `proceed` (unseen keys removed) |
| Preview | Discarded | Cancel | — | `reject` → `abortTransaction` |
| Preview | Discarded | the task form is destroyed without OK or Cancel | latest undo name is `Add Profile` (for the abort) | `_form_gone` |
| Preview | Discarded | exception while finalizing OK | — | `_finalize_accept` (`except Exception`: abort, `removeObject` each preview) |
| Preview | Committed | OK | at least one path edge, or manual length > 0 | `accept` → `_finalize_accept` (Transparency 0, colour (0.44, 0.47, 0.5), `commitTransaction`) |
| Committed | Editing | double-click / Edit | `setEdit` mode 0 and `Gui.Control.activeDialog()` is false | `ViewProviderProfile.setEdit` → `EditProfileTaskPanel.open` (Transparency 50, colour (0.8, 0.2, 0.1)) |
| Editing | Committed | OK | — | `EditProfileTaskPanel.accept` (restores appearance, `commitTransaction`) |
| Editing | Committed | Cancel | — | `EditProfileTaskPanel.reject` (`abortTransaction`, then `restore_expressions` and initial values, recompute if changed) |
| Committed | Invalid | recompute with invalid section data | see [errors](#errors-that-make-a-profile-invalid) | `Profile.execute` |
| Committed | Committed | document opened | — | `Profile.onDocumentRestored` (see below) |

The *Invalid* state is FreeCAD's own: the recompute error is shown in the object status. The last valid shape is kept ([angle fillet validation](../../angle-fillet-validation.md), [custom profiles](../../custom-profiles.md)).

### Errors that make a profile invalid

All of these are `ValueError` raised in `Profile.execute` or its helpers:

- **Angle fillets:** `_validate_angle_fillets` checks finite, positive and non-overlapping radii for filleted angles.
- **Custom sections:** `build_custom_section_face` rejects a missing source, open or crossing contours, several regions, and non-coplanar contours.
- **C profiles:** `validate_c_dimensions` checks the dimensions.
- **Fixed sections:** "Unknown V-Slot H/W" and its T-Slot variants, for an unsupported size of `FIXED_SECTION_FAMILIES`.
- **Missing lip:** "LipLength property missing for C profile".

The messages are catalogued in [errors](../../operations/errors.md).

## Document restore (migrations)

| Step | What it does | Code |
|---|---|---|
| C lip | Adds `LipLength = 0.0` to a C profile saved without it | `Profile.onDocumentRestored`; also `run_compatibility_migrations` at the start of every `execute` and `set_properties` |
| Tape length | Sets `Length` to the longest side along the path without a recompute, keeping the touched state | `_utils.py:restore_length` |
| Global section link | Replaces an old local `CustomProfile` link with an `App::PropertyLinkGlobal` and keeps the linked sketch. On failure it prints a console warning; opening never fails | `_utils.py:restore_custom_profile_link` |
| Catalog family | Adds `CatalogFamily` if missing, on the next edit only | `Profile.set_properties` |

## Create panel session

```mermaid
stateDiagram-v2
    [*] --> Previewing: Activated, open() opens transaction Add Profile
    Previewing --> Previewing: selection or input change, proceed
    Previewing --> Previewing: OK without path and length 0, warning
    Previewing --> Finalizing: OK [path edges or length gt 0]
    Finalizing --> Deferred: first custom import while dialog active
    Deferred --> Finalizing: QTimer singleShot 0
    Deferred --> Closed: reject before timer fires, guard
    Finalizing --> Closed: commit succeeded
    Finalizing --> Failed: exception, transaction aborted
    Previewing --> Closed: Cancel
    Previewing --> Closed: form destroyed, _form_gone
    Closed --> [*]
```

| State | Flags (`CreateProfileTaskPanel`) | Notes |
|---|---|---|
| Previewing | `_initializing`, `_mutation_depth` and `_selection_pending` guard re-entrant selection events (`_guard_reconciliation`) | Ctrl-click removals wait for `QTimer.singleShot(0)` so nothing is deleted during observer dispatch (`_canvas_pick`, `_flush_pending_removals`) |
| Finalizing | `_accept_finalizing = True` | Stops `on_input_changed`, `_selection_changed` and `_canvas_pick` |
| Deferred | `_saved_form_proxy`, `_saved_selection`, `_saved_anchor`, `_saved_rotation` | The values are snapshotted because the form is closing. `_needs_first_custom_import` decides when to defer |
| Closed | `_reject_called` or `_preview_closed` | `_finalize_accept` returns False when `_reject_called` |
| Failed | `_accept_finalizing` reset in `finally` | See finding 3 |

The Edit panel has no flags beyond `_initializing`. It is either open (its transaction "Edit Profile" pending) or closed.

## Findings

1. **`Profile.on_changed` is never called.** FreeCAD calls a proxy's `onChanged`, but `profile.py:Profile.on_changed` has another name, and no code in `freecad/maxproframe/` calls it. Property changes reach the shape through the normal touch and recompute, not through this method. Its list of properties (`FilletRadius`, `Centered`) also names properties that `Profile` never adds.
2. **Older profiles without `AnchorX`/`AnchorY` are not migrated.** `Profile.execute` reads `obj.AnchorX` directly. `onDocumentRestored` does not add `AnchorX`/`AnchorY`, and nothing converts legacy `CenteredOnWidth`/`CenteredOnHeight`: the conversion sits in `Profile.__init__`, where a new object never has those properties. Only `EditProfileTaskPanel.initialize_ui` reads the legacy flags. The same goes for `MirrorH`/`MirrorV`, `RotationAngle` and `OffsetX`/`OffsetY`, which `execute` reads with `getattr` defaults (mirrors) or which are driven only by expressions set in `__init__`.
   > Inferred: a document saved before `AnchorX` existed fails to recompute its profiles. To be confirmed with such a file.
3. **A failed OK may leave a panel with no observer.** On a non-deferred OK, `accept` calls `clean()` (selection observer and gate removed) before `_finalize_accept`. If that fails, it aborts the transaction, deletes the previews and returns False.
   > Inferred: FreeCAD keeps a task dialog open when `accept` returns False, so the panel stays open without previews, transaction or selection observer. To be confirmed in the GUI.
4. **Cancel in Edit does not restore the highlight in code.** `EditProfileTaskPanel.open` sets Transparency 50 and a red colour. `accept` restores `_original_appearance`; `reject` does not.
   > Inferred: the view properties come back only if the aborted transaction covers them. To be confirmed in the GUI.
5. **Edit ignores the Extend control.** `BaseProfileTaskPanel.update_profile` → `Profile.set_properties` never writes `OffsetA`/`OffsetB` (the lines are commented out). Only `CreateProfileTaskPanel.update_profile` does. `EditProfileTaskPanel.initialize_ui` never loads the Extend check box from the profile, so it shows the "Default Pre Extend" preference and changing it has no effect.
6. **`CreateProfileTaskPanel.apply` is unreachable.** No code calls it, and the panel defines no `getStandardButtons` or `clicked`.
   > Inferred: FreeCAD shows OK/Cancel only, so the method is unused.
7. **Failed creation cleans up the wrong document.** `make_profile` removes the half-built object with `App.ActiveDocument.removeObject`, but it created the object in `_profile_target_document(sketch)`. When the path's document is not the active one, the orphan stays.
8. **An unknown family gives no clear error.** For a `Family` matching no branch, `execute` reaches `p.copy()`/`p.mirror` with `p` unbound. This raises `UnboundLocalError` instead of an explicit `ValueError`.
9. **Values are changed silently.** [docs/angle-fillet-validation.md](../../angle-fillet-validation.md) states "The user's entered parameter values are never silently clamped or modified" (scoped to angle families). Elsewhere `execute` clamps every bevel to [−60, 60] and overwrites `RadiusSmall = RadiusLarge − Thickness` for a filleted C. Whether that statement should be read as workbench-wide needs a decision.
10. **`EditProfileTaskPanel.dump` is never read.** The panel stores `profile.dumpContent()` and never uses it.

## Open questions

- Should profiles from documents older than `AnchorX`, `MirrorH`, `RotationAngle` and `OffsetX` get a restore migration (finding 2)? TBD (owner: sclMAX)
- Is bevel clamping to ±60 and the C `RadiusSmall` override intended policy (finding 9)? TBD (owner: sclMAX)

See also: [README](README.md) · [Data](data.md) · [Flows](flows.md)
