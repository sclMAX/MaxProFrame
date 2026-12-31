---
title: Profiles — states
owner: sclMAX
sources:
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/view_restore.py
verified: 5027b899
status: current
---

# Profiles — states

A profile has no status property. Its lifecycle comes from where it stands in the panels' document transactions, from its appearance, and from FreeCAD's recompute status. The Create panel has its own session state, held in private flags. Document restore runs migrations.

## Profile object

```mermaid
stateDiagram-v2
    [*] --> Preview: make_profile inside transaction Add Profile
    Preview --> Preview: input change, update_profile
    Preview --> Discarded: path removed or regrouped, Cancel, panel closed, finalize error
    Preview --> Committed: OK, _finalize_accept commits
    Committed --> Editing: setEdit mode 0 [no other task dialog]
    Editing --> Committed: OK, commitTransaction
    Editing --> Committed: Cancel, abortTransaction and restore
    Committed --> Invalid: execute raises
    Invalid --> Committed: valid values, recompute
    Committed --> Committed: document reopened, onDocumentRestored
    Discarded --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Preview | a path edge enters the selection, or a positive manual length | edge not excluded, not seen this pass | `CreateProfileTaskPanel.proceed` → `create_or_update_profile` → `make_profile` → `profile_factory.py:build_profile` (Transparency 80, colour green) |
| Preview | Preview | any value change; for the manual-length profile a name-prefix change re-creates the object (new first, then the old one is removed) | panel not initializing, finalizing or closed | `on_input_changed`, `update_profile`, `create_or_update_profile` |
| Preview | Discarded | the edge's row is removed (X, Ctrl-click) or the path no longer selected | — | `_on_edge_removed`, `proceed` (unseen keys removed) |
| Preview | Discarded | its edges now belong to other pieces, or are attached another way: an edge picked or removed, or the **Curved path** choice changed. The new pieces keep the values | — | `_drop_regrouped_previews`, `_made_as`, `_list_pieces` |
| Preview | Discarded | Cancel | — | `reject` → `abortTransaction` |
| Preview | Discarded | the task form is destroyed without OK or Cancel | latest undo name is `Add Profile` (for the abort) | `_form_gone` |
| Preview | Discarded | exception while finalizing OK | — | `_finalize_accept` (`except Exception`: abort, `removeObject` each preview). A panel still open goes on, see [Create panel session](#create-panel-session) |
| Preview | Committed | OK | at least one path edge, or manual length > 0 | `accept` → `_finalize_accept` (Transparency 0, colour `profile.py:PROFILE_COLOR`, `commitTransaction`) |
| — | Committed | `profile_factory.py:make_profile` from a script: no preview and no transaction of its own | every input checked first | `build_profile`; on an exception every profile of the call is removed |
| Committed | Editing | double-click / Edit | `setEdit` mode 0 and `Gui.Control.activeDialog()` is false | `ViewProviderProfile.setEdit` → `EditProfileTaskPanel.open` (Transparency 50, colour (0.8, 0.2, 0.1)) |
| Editing | Committed | OK | — | `EditProfileTaskPanel.accept` (restores appearance, `commitTransaction`) |
| Editing | Committed | Cancel | — | `EditProfileTaskPanel.reject` (`abortTransaction`, then `restore_expressions` and initial values, recompute if changed) |
| Committed | Invalid | recompute with invalid section data | see [errors](#errors-that-make-a-profile-invalid) | `Profile.execute` |
| Committed | Committed | document opened | — | `Profile.onDocumentRestored` (see below) |

The *Invalid* state is FreeCAD's own: the recompute error is shown in the object status. The last valid shape is kept ([angle fillet validation](../../angle-fillet-validation.md), [custom profiles](../../custom-profiles.md)); a profile that was never valid has none. OK does not refuse a profile in error, in Create or in Edit: it is committed as it is, to correct it later.

### Errors that make a profile invalid

These are `ValueError` raised in `Profile.execute` or its helpers:

- **Angle fillets:** `_validate_angle_fillets` checks finite, positive and non-overlapping radii for filleted angles.
- **Custom sections:** `build_custom_section_face` rejects a missing source, open or crossing contours, several regions, and non-coplanar contours.
- **C profiles:** `validate_c_dimensions` checks the dimensions.
- **Fixed sections:** "Unknown V-Slot H/W" and its T-Slot variants, for an unsupported size of `FIXED_SECTION_FAMILIES`.
- **Missing lip:** "LipLength property missing for C profile".
- **Bent pieces:** the table below.

An error of a bent piece leaves its shape, placement, `ProfileLength`, `Length`, weight, price and bend properties as they were: `execute` sets them only once the new solid is made.

| Cause | Code |
|---|---|
| The path object is gone, `Target` names no edge, or an edge is no longer a straight edge or an open arc | `profile.py:bent_path` |
| Two edges in a row no longer meet tangent, within the limits that joined them | `profile_chain.py:chain_runs`, `_senses` |
| A closed path is open now (`ClosedPath`, or a joint in the middle of the first edge) | `profile.py:bent_path`, `profile_chain.py:chain_runs` |
| The section is not at end A: `MapPathParameter` was changed, or `AttachmentOffset` moves the piece along its path | `profile.py:_check_attached` |
| The K-factor leaves nothing of a bend to cut: "{}: with a K-factor of {} nothing is left of the bend at {} to cut: make it larger than {}" | `Profile._bent_shape`, `profile_chain.py:Run.cut_gain` |
| The section reaches the axis of a bend: the radius is too small for it | `profile_chain.py:Run.clears`, `error_messages.py:axis_reached` |
| `OffsetA` or `OffsetB` takes off a whole end run, makes a bend of more than 360 degrees, or makes the ends of a closed path overlap | `Profile._bent_shape` |
| The path crosses or overlaps itself. Runs that only touch are valid, and so are the two ends of a loop at their one sharp corner | `profile_chain.py:overlap`, `Profile._tip_overlap` |
| A bevel at an end that is a bend, on a straight run shorter than the cut, or on a closed path | `Profile._beveled_ends` |
| The swept solid is not one valid solid, or misses more than 0.1 % of its expected volume (`VOLUME_TOLERANCE`) | `Profile._bent_shape`, `_swept_solid` |

The messages are catalogued in [errors](../../operations/errors.md).

## Straight and bent

Nothing stores whether a profile is bent as a choice. Each recompute reads it from `Target` and the edges it names (`profile.py:bent_path`).

```mermaid
stateDiagram-v2
    state "One arc" as OneArc
    state "Several edges" as Chain
    [*] --> Straight: straight edge, or no path
    [*] --> OneArc: one circular arc
    [*] --> Chain: tangent chain with an arc
    Straight --> OneArc: the edge becomes an arc
    OneArc --> Straight: the edge becomes straight
    Chain --> Chain: path edited, still tangent
    Chain --> Broken: an edge gone or not tangent
    OneArc --> Broken: path or edge gone
    Broken --> Chain: path repaired
    Broken --> OneArc: path repaired
    Chain --> OneArc: Target cut down to one arc
    Straight --> Chain: Target given a chain
```

| State | How it is told | Properties |
|---|---|---|
| Straight | `Target` names one edge that is not an arc, or there is no `Target` | no bend property; `BendRoll` only when it is welded next to a bend |
| One arc | `Target` names one open circular arc | `BendRadius`, `BendAngle` |
| Several edges | `Target` names two or more edges | `BendRadii`, `BendAngles`; `ClosedPath` when made closed |
| Broken | `bent_path` raises | those of the last valid recompute |

- A broken path is only an error for a profile that was bent before (`BendRadius` or `BendRadii` tells it) or that names several edges. For a straight profile see [finding 13](#findings).
- A bent piece never splits by itself. When a corner of its path is no longer tangent it is broken, not two pieces.
- Only the Create panel offers **One bent piece** or **One piece per edge**. The Edit panel cannot change it.

A piece made with **One piece per edge** has a second, smaller state in `BendEdge`:

| From | To | Trigger | Code |
|---|---|---|---|
| Matches its bent path | On its own | its edge is no longer joined tangent to a bend of that path. The section turns back to that of a lone profile and the Report view warns | `profile.py:_welded_up`, `_leave_path` |
| On its own | Matches its bent path | the edge is joined again | `profile.py:_welded_up`, `_set_roll` |
| either | On its own, for good | `Target` moves to an edge outside that path: `BendEdge` is removed | `profile.py:_leave_path` |

## Document restore (migrations)

| Step | What it does | Code |
|---|---|---|
| C lip | Adds `LipLength = 0.0` to a C profile saved without it | `Profile.onDocumentRestored`; also `run_compatibility_migrations` at the start of every `execute` and `set_properties` |
| K-factor | Adds `BendKFactor` = 0.5 to a profile saved without it, keeping the touched state | `Profile.onDocumentRestored`, `profile.py:_add_bend_k_factor` |
| Tape length | Sets `Length` to the longest side along the path without a recompute, keeping the touched state. A piece bent over several edges keeps its saved `Length`: its shape does not tell it | `Profile.onDocumentRestored`, `_utils.py:restore_length` |
| Global section link | Replaces an old local `CustomProfile` link with an `App::PropertyLinkGlobal` and keeps the linked sketch. On failure it prints a console warning; opening never fails | `_utils.py:restore_custom_profile_link` |
| View | Gives a profile saved without the GUI its view provider, colour and visibility. One that has its view provider is left as it is | `view_restore.py:restore_view` |
| Arc paths | None on opening. A profile on an arc saved as a straight bar, before bent profiles existed, becomes bent at its next recompute | `profile.py:bent_path` |
| Catalog family | Adds `CatalogFamily` if missing, on the next edit only | `Profile.set_properties` |

## Create panel session

```mermaid
stateDiagram-v2
    [*] --> Previewing: Activated, open() opens transaction Add Profile
    Previewing --> Previewing: selection or input change, proceed
    Previewing --> Previewing: OK without path and length 0, told in the panel
    Previewing --> Finalizing: OK [path edges or length gt 0]
    Finalizing --> Deferred: first custom import while dialog active
    Deferred --> Finalizing: QTimer singleShot 0
    Deferred --> Closed: reject before timer fires, guard
    Finalizing --> Closed: commit succeeded
    Finalizing --> Failed: exception, transaction aborted
    Failed --> Previewing: panel open, _resume
    Failed --> Closed: OK was deferred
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
| Failed | `_creation_failed = True`, `_accept_finalizing` reset in `finally` | An open panel shows the cause, opens a new "Add Profile" transaction and observes the selection again; the next change makes the previews again (`_resume`, `proceed`). After a deferred OK the panel is already closed, and FreeCAD notifies the cause (`error_messages.py:tell`) |

`_one_piece` holds the **Curved path** choice apart from its control, because a deferred OK runs once the form is gone. `_nothing_told` keeps the text about the missing edges or length until one is given.

The Edit panel has no flags beyond `_initializing`. It is either open (its transaction "Edit Profile" pending) or closed.

## Findings

1. **`Profile.on_changed` is never called.** FreeCAD calls a proxy's `onChanged`, but `profile.py:Profile.on_changed` has another name, and no code in `freecad/maxproframe/` calls it. Property changes reach the shape through the normal touch and recompute, not through this method. Its list of properties (`FilletRadius`, `Centered`) also names properties that `Profile` never adds.
2. **Older profiles without `AnchorX`/`AnchorY` are not migrated.** `Profile.execute` reads `obj.AnchorX` directly. `onDocumentRestored` does not add `AnchorX`/`AnchorY`, and nothing converts legacy `CenteredOnWidth`/`CenteredOnHeight`: the conversion sits in `Profile.__init__`, where a new object never has those properties. Only `EditProfileTaskPanel.initialize_ui` reads the legacy flags. The same goes for `MirrorH`/`MirrorV`, `RotationAngle` and `OffsetX`/`OffsetY`, which `execute` reads with `getattr` defaults (mirrors) or which are driven only by expressions set in `__init__`.
   > Inferred: a document saved before `AnchorX` existed fails to recompute its profiles. To be confirmed with such a file.
3. **Fixed: a failed OK left a panel with no observer.** `CreateProfileTaskPanel._resume` now opens a new transaction and registers the observers again.
4. **Cancel in Edit does not restore the highlight in code.** `EditProfileTaskPanel.open` sets Transparency 50 and a red colour. `accept` restores `_original_appearance`; `reject` does not.
   > Inferred: the view properties come back only if the aborted transaction covers them. To be confirmed in the GUI.
5. **Edit ignores the Extend control.** `BaseProfileTaskPanel.update_profile` → `Profile.set_properties` never writes `OffsetA`/`OffsetB` (the lines are commented out). Only `CreateProfileTaskPanel.update_profile` does. `EditProfileTaskPanel.initialize_ui` never loads the Extend check box from the profile, so it shows the "Default Pre Extend" preference and changing it has no effect.
6. **`CreateProfileTaskPanel.apply` is unreachable.** No code calls it, and the panel defines no `getStandardButtons` or `clicked`.
   > Inferred: FreeCAD shows OK/Cancel only, so the method is unused.
7. **Fixed: failed creation cleaned up the wrong document.** `profile_factory.py:build_profile` removes the half-built object from the document it added it to.
8. **An unknown family gives no clear error.** For a `Family` matching no branch, `execute` reaches `p.copy()`/`p.mirror` with `p` unbound. This raises `UnboundLocalError` instead of an explicit `ValueError`. `profile_factory.py:make_profile` checks the family of its `dims`, so this takes a `Family` typed in the property editor or a bad catalog.
9. **Values are changed silently.** [docs/angle-fillet-validation.md](../../angle-fillet-validation.md) states "The user's entered parameter values are never silently clamped or modified" (scoped to angle families). Elsewhere `execute` clamps every bevel to [−60, 60] and overwrites `RadiusSmall = RadiusLarge − Thickness` for a filleted C. Whether that statement should be read as workbench-wide needs a decision.
10. **`EditProfileTaskPanel.dump` is never read.** The panel stores `profile.dumpContent()` and never uses it.
11. **A chain left without arcs has no clear error.** If every arc of a bent piece becomes a straight edge in line with the others, `chain_runs` accepts the path, but `Profile.execute` looks for the first bend with `next(...)` and no default.
    > Inferred: the piece is in error with a bare `StopIteration` instead of a message. Read from the code, not run.
12. **A free-standing profile made with Extend is longer than its `Length`.** `execute` extrudes `ProfileLength + OffsetA + OffsetB` and uses it for the weight and the price, but `_utils.py:length_along_normal` returns `ProfileLength` alone when there is no `Target`. The bevels do not change that `Length` either.
    > Inferred: the lists then show a bar shorter than the solid. Read from the code, not run.
13. **A straight profile whose path is gone fails late.** `execute` falls back to `ProfileLength + OffsetA + OffsetB`, although `ProfileLength` already includes both offsets, and sets that shape. Then `length_along_normal` cannot read the edge and raises. A bent piece checks its path first.
    > Inferred: with nonzero offsets the profile is in error with a shape longer than its last valid one, and with a raw Python message. Read from the code, not run.

## Open questions

- Should profiles from documents older than `AnchorX`, `MirrorH`, `RotationAngle` and `OffsetX` get a restore migration (finding 2)? TBD (owner: sclMAX)
- Is bevel clamping to ±60 and the C `RadiusSmall` override intended policy (finding 9)? TBD (owner: sclMAX)
- Should `Length` of a free-standing profile include `OffsetA` and `OffsetB` (finding 12)? TBD (owner: sclMAX)

See also: [README](README.md) · [Data](data.md) · [Flows](flows.md)
