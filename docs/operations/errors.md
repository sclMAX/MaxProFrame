---
title: Error catalog
owner: sclMAX
sources:
  - freecad/maxproframe/frameforge_exceptions.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/proxy_restore.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/ff_tools.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/utilities.py
  - freecad/maxproframe/agent_tools.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/c_profile.py
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/miter_geometry.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/folded_bent.py
  - freecad/maxproframe/unfolded_bent.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/interlock_geometry.py
  - freecad/maxproframe/tab_interlock.py
  - freecad/maxproframe/tab_geometry.py
  - freecad/maxproframe/miter_finger_interlock.py
  - freecad/maxproframe/miter_finger_geometry.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/parametric_line.py
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/file_limits.py
  - freecad/maxproframe/safe_xml.py
  - freecad/maxproframe/custom_profile_cards.py
  - freecad/maxproframe/custom_profile_editor.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/dxf_section_dialog.py
  - freecad/maxproframe/populate_ids.py
  - freecad/maxproframe/populate_ids_tool.py
  - freecad/maxproframe/create_bom.py
  - freecad/maxproframe/best_fit.py
  - freecad/maxproframe/create_*_tool.py
verified: a65d5221
status: current
---

# Error catalog

MaxProFrame has no error codes. An error is an exception class plus a translated message, and what the user sees
depends on where it is caught. This page lists the classes, the ways errors reach the user, and the main messages
by area. The exact text of every message is in the source (and in the `.ts` catalogs); the tables quote the main ones.

## Exception classes

| Class | Base | Raised in | Meaning |
|---|---|---|---|
| `FrameForgeException` | `BaseException` | `frameforge_exceptions.py`; raised by `drill_hole.py`, `extruded_cutout.py`, `create_extruded_cutout_tool.py`, and by `bent_axis.py:bent_path` for them | Invalid input of a Cutout / Hole or Drill Hole (no face, face square to the axis, too many holes, a bent piece that changed under it). |
| `MiterError` | `RuntimeError` | `miter_geometry.py`; raised by `miter_geometry.py` and `trimmed_profile.py` | An End Miter, Extend / Cut or Notch cannot be built. |
| `ChainError` | `ValueError` | `folded_chain.py` | The selected profiles do not form a foldable chain. |
| `UnfoldError` | `ValueError` | `unfolded_geometry.py`; raised by `unfolded_geometry.py`, `folded_bar.py`, `folded_bent.py`, `unfolded_bent.py` | A folded corner cannot unfold with its settings, or a bent piece has no straight bar. |
| `InterlockError` | `ValueError` | `interlock_geometry.py`; raised by `interlock_geometry.py`, `tab_interlock.py`, `tab_geometry.py`, `miter_finger_interlock.py`, `miter_finger_geometry.py` | Fingers or tabs do not fit, or the faces make no joint. At a folded corner the bar turns it into an `UnfoldError` (`unfolded_geometry.py:_bends`). |
| `SectionAssetRefused` | `ValueError` | `section_asset_guard.py` | A section `.FCStd` that must not be opened. The message has the file name and the reason. |
| `SectionAssetUnreadable` | `OSError` | `section_asset_guard.py` | A section `.FCStd` that could not be read (missing, permissions, I/O): nothing says it is unsafe. |
| `FileTooLarge`, `NotARegularFile` | `ValueError` | `file_limits.py` | A library JSON or DXF file over the size limit, or a FIFO, device or other special file in its place. |
| `ValueError`, `FileExistsError`, `FileNotFoundError` | built-in | `library_manager.py`, `section_library.py`, `library_archive.py`, `dxf_section_import.py`, `section_capture.py`, `safe_xml.py`, `profile.py`, `profile_chain.py`, `custom_section_geometry.py`, `c_profile.py`, `profile_pattern.py`, `populate_ids.py`, `create_bom.py`, `best_fit.py`, and the checks of the `make_*` functions (`_utils.py`, `profile_factory.py`) | Invalid library data, files, parameters or arguments. |

`FrameForgeException` derives from `BaseException`, not `Exception`, so handlers written as `except Exception`
(for example `create_edit_balloons_tool.py:apply_in_transaction`, `create_profiles_tool.py:CreateProfileTaskPanel.accept`)
do not catch it. `extruded_cutout.py:ExtrudedCutout._cut`, `pattern_extents` and
`create_extruded_cutout_tool.py:CreateExtrudedCutoutTaskPanel._pattern_warnings` catch it by name. One case nobody catches is
in the [findings of cutouts and holes](../features/cutouts-and-holes/README.md#findings).

> Inferred: the `BaseException` base is inherited from FrameForge (the class name says so) rather than chosen; see
> Open questions.

## How errors reach the user

| Channel | Mechanism | Example |
|---|---|---|
| Object in error | An exception in a FeaturePython `execute` leaves the object invalid; FreeCAD shows it in the tree and its status string holds the message. Panels read it back with `obj.isValid()` and `obj.getStatusString()`: `error_messages.py:failures` gives one line per object, `show_failures` the first 3 (`MAX_SHOWN`) in the label of the panel. With no panel open, FreeCAD itself notifies the pieces a recompute leaves in error, all in one box, and writes them to the Report view (`error_messages.py` module docstring). | `MiterError` in `TrimmedProfile.execute` |
| Panel message, OK disabled | Task panels collect problems and show them in the panel; OK stays disabled until they are fixed. | `create_folded_bar_tool.py` `_check` / `problems`; `create_interlock_tool.py` `_refusal` |
| Panel message, OK refused | OK stays enabled; pressing it shows the reason and leaves the panel open. | `populate_ids_tool.py:PopulateIDsTaskPanel._show_message`; `create_drill_hole_tool.py:DrillHoleTaskPanel.accept` |
| Text in the open panel | `error_messages.py:tell` with a label: shown there and written once to the Report view, without a notification. | `create_profiles_tool.py`, `custom_profile_editor.py`, `create_bom_tool.py` (`label_errors`); `library_manager_dialog.py:ProfileLibraryManagerDialog._tell` (status line, or the profile editor while it is up) and `_add_dxf_section` (the capture or DXF review) |
| Notice under the library list | Stays while its cause does. | `library_manager_dialog.py:ProfileLibraryManagerDialog._show_library_notices` |
| FreeCAD notification | `error_messages.py:tell` without a label, when no panel is open: `App.Console.PrintError` notifies and writes to the Report view. | `create_profiles_tool.py:CreateProfileTaskPanel._finalize_accept`, once OK has closed the panel |
| Modal dialog | `QMessageBox`, only when the user must decide something, loses changes or has to check and save a repaired project. | `library_manager_dialog.py` (unsaved changes, deletions, a section edit closed with its changes lost), `custom_profile_editor.py`, `proxy_restore.py:ProjectRepair._tell` |
| Report view | `App.Console.PrintError` / `PrintWarning`. | `parametric_line.py:ParametricLine.execute`, `trimmed_profile.py`, `folded_bar.py`, `view_restore.py`, `proxy_restore.py`, `custom_profile_cards.py` |
| Status bar | `show_status`, 10 s (`STATUS_TIMEOUT_MS = 10000`). | `create_edit_balloons_tool.py:apply_in_transaction` |

Commands run their change inside one document transaction and abort it on failure, so a refused operation leaves the
document as it was (`create_profiles_tool.py:CreateProfileTaskPanel.accept` calls `abortTransaction`;
`create_edit_balloons_tool.py:apply_in_transaction`: "a failure leaves `doc` as it was"). The `make_*` functions open no
transaction: what a script finds after an error is in [arguments of the make_ functions](#arguments-of-the-make_-functions).

Only a message the code passes to `translate` follows the language of FreeCAD. Many are always in English, also inside a
translated text (`Could not import DXF: …`): most of those of `profile.py`, those of `library_archive.py`,
`dxf_section_import.py`, `section_capture.py`, `section_library.py` and `file_limits.py`, the errors `library_manager.py`
raises, and the arguments of the `make_*` functions.

## Catalog

"Recoverable" means the user can fix the input and retry in the same session without losing work.

### Workbench start and preferences

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `MaxProFrame: <module> is not available: <error>` | `init_gui.py:MaxProFrame.Initialize` | `PartGui`, `SketcherGui` or `PartDesignGui` failed to import. | Report view warning; the workbench opens without that module's borrowed commands. | yes (FreeCAD install issue) |
| `MaxProFrame: could not migrate the legacy preferences: <error>` | `ff_tools.py:_migrate_legacy_preferences` | Copy from `Preferences/MaxProFrame` failed. | Report view warning; preferences keep working; retried next session. | yes |

### Opening a document ([recompute and observers](../features/recompute-and-observers/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `MaxProFrame: the saved visibility of <path> was not read, its pieces open shown unless another is made from them: <error>` | `view_restore.py:_saved` | The `Document.xml` of a document saved without the GUI cannot be read. | Report view warning, once per file; the document opens. | yes, hide them by hand |
| `MaxProFrame: the view of <label> was not restored: <error>` | `view_restore.py:restore_view`, `proxy_restore.py:_restore_views` | An object saved without the GUI, or one of a repaired project, could not get its view provider or its colors. | Report view error; the document opens and the other objects are restored. | yes |
| `<project>: this project was saved while MaxProFrame was not loaded.` with `Pieces repaired: <n>. Recompute the project, check it and save it to keep the repair.` | `proxy_restore.py:ProjectRepair.repair` | The pieces had lost their proxies; they have them back. | Message box and Report view warning. | yes, recompute and save |
| The same first line with `Not repaired, make them again: <labels>` | `proxy_restore.py:ProjectRepair.repair` | The type and properties of a piece do not match one kind only. It is left as it was. | Same box, with 10 labels at most (`MAX_NAMES`); the Report view has them all. | no, make the piece again |
| `MaxProFrame: <label> was not brought up to date: <error>` | `proxy_restore.py:restore_proxies` | The `onDocumentRestored` of a repaired piece failed. | Report view warning; the piece keeps its proxy, and the next recompute reports what is wrong with it. | yes |

### Common to several tools

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `<profile> is a bent piece: this tool does not follow its bends yet.` | `profile_chain.py:_problem` (`bent_problem`, `miter_problem`, `chain_problem`) | A bent piece given to a tool that does not take it: Notch, Interlock (but fingers at a folded corner); a Between faces pattern, for one over several edges; for End Miter and Extend / Cut, a profile over one arc, one with holes or cutouts, a loop with itself or a Link to a bent piece. | Panel message; `ValueError` in a script. Object in error when its profile was bent later. | yes, use a straight piece |
| `<label> is not a profile`, `<label> cannot trim itself` | `create_extend_cut_tool.py:piece_problem` | The piece picked is no profile, trim, cutout or hole, or is built on the trim edited. | Panel message; the first one is a `ValueError` in a script. | yes |
| `MaxProFrame: close the active task dialog before editing a profile.` (also `a folded bar`, `an interlock`, `a pattern`) | `setEdit` in `profile.py`, `folded_bar.py`, `interlock.py`, `profile_pattern.py` | Double-click with another task panel open. | Report view message; nothing opens. | yes |

### Profiles ([profiles](../features/profiles/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Failed to create profile: <error>` | `create_profiles_tool.py:CreateProfileTaskPanel.accept` | Any exception while creating profiles. | The text in the panel while it is open, else a FreeCAD notification; once in the Report view. The transaction is aborted and imported sketches of the session are removed; an open panel keeps working and the next change makes the previews again. | yes |
| `Select Edges or set Length to create a profile` | `create_profiles_tool.py:CreateProfileTaskPanel._tell_nothing_to_make` | OK without a path edge and with length 0. | Text in the panel, which stays open. | yes |
| `RadiusLarge …`, `RadiusSmall … cannot exceed Thickness …`, `Fillet radii overlap: …`, `Unknown V-Slot H/W` and its T-Slot variants, `LipLength property missing for C profile` | `profile.py:Profile._validate_angle_fillets`, `Profile.execute` | Profile parameters out of range or unknown size. | Profile in error after recompute. | yes, fix the property |
| `Lip length … must be greater than thickness …` and the other checks of a C section | `c_profile.py:validate_c_dimensions` | Dimensions that make no C section. | Profile in error after recompute. | yes, fix the property |
| `Custom profile contains open contours; all contours must be closed`, `Custom profile must contain exactly one connected material region, …`, `Custom profile source is missing` and others | `custom_section_geometry.py:build_custom_section_face` | The sketch of a Custom Profile is not a valid section. | Profile in error after recompute; in a capture, DXF or section edit, the reason in its panel. | yes, fix the sketch |
| `<label>: its CustomProfile link could not be turned into a global one.` | `_utils.py:restore_custom_profile_link` | A document saved with a local `CustomProfile` link could not be migrated on open. | Report view warning; the document still opens. | yes |

Bent pieces. Each message starts with the label of the profile. The profile is in error and keeps its last shape, length and
weight; an open Create or Edit panel shows the message. The causes and what is kept are in
[profile states](../features/profiles/states.md#errors-that-make-a-profile-invalid).

| Message | Raised in | Cause | Recoverable |
|---|---|---|---|
| `…: the path of this bent piece is gone`, `…: its Target names no edge of <path> to follow`, `…: <path> has no straight edge or circular arc <edge> any more` | `profile.py:bent_path` | The path or one of its edges was deleted, or the edge is another curve now. | yes, repair the path or `Target` |
| `…: the path of this bent piece is broken: <edge> does not continue <edge> tangent to it`, `…: the path of this bent piece is broken: it was closed and is open now` | `profile.py:bent_path`, `profile_chain.py:chain_runs` | The edges no longer join tangent, or a closed path was opened. | yes |
| `…: its section is away from end A of its path: with MapReversed <on/off> its MapPathParameter must be …`, `…: its AttachmentOffset moves it <n> mm along its path, …` | `profile.py:_check_attached` | The attachment was changed by hand. | yes, as the message says |
| `<profile>: with a K-factor of <k> nothing is left of the bend at <edge> to cut: make it larger than <n>` | `profile.py:Profile._bent_shape` | The K-factor of a bent piece is too small for its radius. | Object in error; panel message. | yes, type a larger one |
| `…: the section reaches the axis of the bend at <edge>: the radius is <r> mm and the section reaches <n> mm toward the center. Make the radius larger or move the section away from the center.` | `error_messages.py:axis_reached`, from `Profile._bent_shape` | The radius is too small for the section. | yes |
| `…: OffsetA (<n> mm) takes off all of the <n> mm of the path edge <edge>`, `…: OffsetA (…) and OffsetB (…) leave no bend: …`, `… a bend of more than 360 degrees`, `… overlap at the joint of its closed path` | `profile.py:Profile._bent_shape` | The end offsets do not suit the path. | yes, change the offsets |
| `…: its path crosses or overlaps itself: the bent piece goes through <edge> and <edge>` | `profile.py:Profile._bent_shape` | Two runs of the piece take the same place. | yes |
| `…: the bevel at end <end> goes <n> mm into the piece, which has <n> mm of straight there: …`, `…: its path is closed: its two ends meet at one joint, where a bevel at end <end> cannot be cut` | `profile.py:Profile._beveled_ends` | A bevel that does not fit in the straight run of its end, or on a closed path. | yes |
| `…: no valid solid of its section can be made along its path` | `profile.py:Profile._bent_shape` | The swept solid is not one valid solid. | yes, change the path or the section |

Two Report view warnings leave a valid profile: `…: its edge is not joined to the bends it was made to match: …`
(`profile.py:_leave_path`, a piece made with **One piece per edge**) and `…: its AttachmentOffset does not follow
RotationAngle, OffsetX and OffsetY: …` (`profile.py:bending_roll`, an expression of the user on `AttachmentOffset`).

### Cuts ([cuts](../features/cuts/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `<tool>: the profile section is not a closed face and cannot be extended.` | `miter_geometry.py` | Open section. | Object in error; panel shows it. | yes |
| `<tool>: the joint is too far to extend the profile (<n> mm, limit <m> mm).` | `miter_geometry.py` | Extension longer than `EXTENSION_LIMIT` (10) section diagonals. | Object in error; panel shows it. | yes |
| `End Miter: profiles overlap in the same direction.`, `End Miter: the profile does not cross its own path.` | `miter_geometry.py` | Degenerate joint. | Object in error. | yes |
| `The section of <piece> has splines: its miters may come out with a wrong length. Draw the section with lines and arcs.` | `create_end_miter_tool.py:EndMiterTaskPanel._plan` (`_has_splines`) | A mitered profile has a custom section with splines. | Panel message; OK still makes the miters. | yes, draw the section again |
| `<profile>: the side to keep is not clear: this cut would leave it going through <target>. Choose the side with Flip side.` | `trimmed_profile.py:TrimmedProfile._extend_cut` | `KeepEnd` is Auto, the target is a whole profile near the middle, and the piece Auto keeps would go through it. | Object in error, with its last shape; panel message. | yes, Flip side (`KeepEnd` Start or End) |
| `Extend / Cut: the target plane is parallel to the profile axis.` | `trimmed_profile.py` (`_extend_cut_side`, `_bent_cut_side`) | Target face parallel to the profile. | Object in error; panel message. | yes |
| `<profile> runs parallel to the target: it cannot reach it`, `<profile> cannot be cut at its folded corner with <target>.` | `create_extend_cut_tool.py:parallel_problem`, `fold_problem`; `create_end_miter_tool.py:_fold_problem` | The same case found when picking; a trim or an End Miter at a folded corner of a Folded Bar. | Panel message. | yes |
| `Extend / Cut: the profile axis crosses no face of <target>, or enters it by a hole or a cutout. Pick the face to end on.` | `trimmed_profile.py:TrimmedProfile._no_face` | A whole target the profile does not point at, or with a drill hole or a cutout where its axis enters. | Object in error; panel message. | yes, pick a face |
| `Extend / Cut: the target face <face> of <target> is not planar.` | `trimmed_profile.py:TrimmedProfile.target_face` | The target face is not flat, or was lost after a change of the target ([finding F3](../features/cuts/states.md#findings)). | Object in error; panel message. | yes, pick the face again |
| `<profile> is a bent piece: pick a flat face of one of its straight runs, not the whole piece, a bend or an end.` | `trimmed_profile.py:target_problem` | The target of an Extend / Cut is a bent piece, and what was picked is no flat side of a straight run. | Panel message; `ValueError` in a script. Object in error when the target was set by hand. | yes, pick such a face |
| `<profile>: the face this cut ends on cannot be told since the piece changed: edit the cut and pick the face again.` | `trimmed_profile.py:TrimmedProfile._bent_target_face` | The edges of the path of a bent target, or its section, changed, or it was detached ([bent target](../features/cuts/states.md#bent-target)). | Object in error, with its last shape; panel message. | yes, pick the face again |
| `<profile>: its path was bent and now is straight, or the other way round: edit this cut, check the side it keeps and press OK, or change it with Flip side` | `trimmed_profile.py:TrimmedProfile.execute` | The path of an Extend / Cut changed kind ([side asked again](../features/cuts/states.md#side-asked-again)). | Object in error, with its last shape; panel message. | yes, OK in its panel |
| `<profile>: its path is closed: its two ends meet at one joint, where no cut can be made`, `<profile>: its end <end> finishes in a bend: an end is cut on a straight run only, add one there` | `trimmed_profile.py:BentMember.check_end` | An End Miter or Extend / Cut at an end of a bent piece that takes none. | Object in error; panel message. | yes |
| `<profile>: the cut at end <end> goes <n> mm into the piece, which has <n> mm of straight there: …` | `profile.py:Profile._beveled_ends` | The cut is longer than the straight run of that end. | Object in error; panel message. | yes, make the run longer |
| `<profile>: the cut at end <end> does not reach its target: <trim>, made before it, left that end shorter: change or delete it` | `trimmed_profile.py:BentMember.check_reach` | A trim under this one stops it before its target. | Object in error, with its last shape; panel message. | yes |
| `<trim>: its cut is not worked out yet, recompute it` | `trimmed_profile.py:bent_miters` | A trim of a bent piece under this one was never recomputed. | Object in error. | yes, recompute |
| `Notch: the gap of <g> mm cannot be applied to <target>.` | `trimmed_profile.py` | OCC offset of the target failed at every tolerance. | Object in error; panel message. | yes, change the gap |
| `<label>: no trimming face cuts the profile, it is left uncut.` | `trimmed_profile.py` | Boundary does not reach the profile. | Report view warning; shape left uncut. | yes |
| `<label>: the target does not cross the profile, there is no side to choose.` | `create_extend_cut_tool.py` | Keep-end choice impossible. | Panel message. | yes |

### Cutouts and holes ([cutouts and holes](../features/cutouts-and-holes/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Cutout / Hole: no face to cut.` / `… <body> no longer has the face <face>.` | `extruded_cutout.py:cut_face` | Face missing after the body changed, and no other face where the sketch is. That face is looked for (`follow_face`) only on a straight piece with an Extend / Cut and no End Miter (`may_lengthen`). | Object in error: `cut_face` runs before the `try` of `ExtrudedCutout._cut`. The depth panel gives no warning on a straight piece (`pattern_extents` returns `None`). | yes, pick the face again |
| `Cutout / Hole: a dimension of <sketch> is taken from an edge of the piece that moved without it. …` | `extruded_cutout.py:ExtrudedCutout._cut` (`measured_from_moved_edge`) | A trim went from shortening the piece to lengthening it, or the reverse: FreeCAD lost the edge and left the sketch at the old distance. Checked only on a straight piece with an Extend / Cut and no End Miter (`may_lengthen`). | Object in error. | yes: dimension the sketch from the other end, or put the beam back |
| `Cutout / Hole: the pattern makes <n> cutouts, at most 1000.` | `extruded_cutout.py:pattern_offsets` | Pattern too large (`MAX_CUTOUTS`). | Object in error. The depth panel shows it on a bent piece only ([finding](../features/cutouts-and-holes/README.md#findings)). | yes |
| `Cutout / Hole: the face is square to the profile axis, the pattern has no direction.` | `extruded_cutout.py:path_direction` | Pattern on an end face. | Object in error; panel warning when copies are asked for. | yes |
| `Cutout / Hole: the sketch is not parallel to the face …`, `… the pattern has no direction: its face does not go along the straight or bend.`, `… a cutout is past the end of its straight or bend: …` | `extruded_cutout.py:_bent_regions`, `_run_extent`, `_bent_cut` | A cutout on a bent piece. | Object in error; panel warning. | yes |
| `Error: Both the Sketch and baseObject properties must be set.` | `extruded_cutout.py:ExtrudedCutout._cut` | The cutout has no sketch, or no piece. | Report view error; the object stays valid with the shape it had. | yes |
| `No face selected. Please select a face.`, `Both a valid sketch and an object with a shape must be selected.` | `create_extruded_cutout_tool.py` (direct creation from a selection) | Wrong preselection. A bend of a Folded Bar and a face of a bent piece that takes no cutout give their own reason here. | `FrameForgeException`, uncaught by the command: nothing is created. | yes |
| `Drill Hole: no face to drill.`, `… the face is square to the profile axis.`, `… <face> of <body> is not planar.` | `drill_hole.py` | Missing, end or curved face. | Object in error. | yes |
| `The face <face> of <piece> is curved: …`, `The face <face> of <piece> goes across the bent piece, …` | `bent_axis.py:bent_face_problem` | A curved face or an end of a bent piece; also a side that became curved. | Panel message, nothing is made (`ValueError` in a script). Object in error when its side changed. | yes, pick a flat side |
| `Drill Hole: a hole is past the end of its straight or bend: …` | `drill_hole.py:DrillHole.bent_centers` | Offset or pattern longer than the run on a bent piece. | Object in error; panel message. | yes |
| `Drill Hole: the path of <piece> has other straights and bends now. …`, `Cutout / Hole: the path of <piece> has other straights and bends now. …` | `extruded_cutout.py:runs_changed` | Lines or arcs were added to the path or taken away from it: the face may be another one. | Object in error; panel message. | yes: pick the face of the hole again; double-click the cutout and press OK |
| `Cutout / Hole: it is on another side of <piece> now. …` | `extruded_cutout.py:side_changed` | FreeCAD gave the face another number, or the sketch went to another run. | Object in error; panel message. | yes: double-click the cutout and press OK |
| `Cutout / Hole: the pattern goes along one straight or bend, …` | `extruded_cutout.py:_bent_cut` | A pattern on a bent piece with shapes of the sketch in more than one run. | Object in error; panel warning. | yes |
| `Cutout / Hole: the sketch cuts nothing of <piece>: …` | `extruded_cutout.py:_nothing_cut`, from `ExtrudedCutout._cut` | The sketch is off the piece, or inside an older cutout. | On a bent piece, object in error and panel warning. On a straight one the object is valid: `fp.CutoutWarning`, panel warning and Report view warning. | yes |
| `Cutouts that cut nothing of <piece>: <n> of <n>. …`, `Cutout / Hole: none of the <n> cutouts cuts anything of <piece>: …` | `extruded_cutout.py:_idle_warning` | Some or all copies of the pattern of a cutout cut nothing of a straight piece. | The object is valid: `fp.CutoutWarning`, panel warning and Report view warning, once until it changes. | yes |
| `Cutout / Hole: the section of <piece> was moved on its path. …` | `extruded_cutout.py:section_moved` | The offsets, anchor, rotation or mirror of a bent profile changed after the cutout was placed. | Object in error; panel message. | yes: move the sketch if needed, double-click the cutout and press OK |
| `Cutout / Hole: <piece> follows another path than the sketch of the cutout: …` | `extruded_cutout.py:_on_path_of` | The piece was moved to another sketch. | Object in error; panel warning. | yes: attach the sketch of the cutout to the new path |
| `Drill Hole: there is nothing of <piece> to drill there: …`, `Drill Hole: none of the <n> holes drills anything of <piece>: …` | `drill_hole.py:_drills_nothing` | The hole is off the piece, inside a larger hole, or its wall moved away as the section changed; no hole of the pattern cuts. | Object in error; panel message. | yes |
| `Drill Hole: the straight or bend the hole was on is gone. …` | `drill_hole.py:_run_gone` | A trim left nothing of the run of the hole. | Object in error; panel message. | yes, pick the face again |
| `<piece> is in error.` | `bent_axis.py:bent_path`, `extruded_cutout.py:_bent_regions` | The bent piece, a cut under the hole or cutout, or the sketch of the cutout, is in error. | Object in error; panel message. | yes, once the piece is right |
| `Drill Hole: no hole to drill. …`, `Drill Hole: the pattern makes <n> holes, at most 1000.` | `drill_hole.py:pattern_positions` | Empty or too large pattern (`MAX_HOLES`). | Object in error; panel message. | yes |
| Reference warning (`fp.ReferenceWarning`), for example "The reference vertex changed: check the hole." | `drill_hole.py:DrillHole` | Reference corner gone after a section change (CHANGELOG v1.15.1). Also `Holes that drill nothing of <piece>: <n> of <n>. …`, when some holes of a pattern cut nothing (`_idle_warning`): the object is valid. | Report view warning and the `ReferenceWarning` property. | yes |

### Joints and folded bars ([joints](../features/joints/README.md), [folded bars](../features/folded-bars/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Select at least two profiles that meet end to end.`, `More than two of the selected profiles meet at one point.`, `<p> is a <family> profile: only Square Hollow and Rectangular Hollow tubes can be folded.`, `<p> follows a curved path: only straight profiles can be folded.` | `folded_chain.py` (`ChainError`) | Selection is not a foldable chain. | Folded Bar panel message, OK disabled; bar in error on recompute. | yes |
| `<p> has a cut on a bend that reaches its fold: move it, or leave more straight between them.` | `unfolded_geometry.py:_check_runs` | A hole or cutout that touches a bend goes, on the straight bar, as far as the corner cuts back. | Panel message, OK disabled; bar in error on recompute. | yes, move the cut or draw a longer straight |
| `<p> needs at least <n> mm of straight between its fold and its bend: it has <n> mm.` | `unfolded_geometry.py:_check_runs` | The corner cuts further into the tube than its bend allows. | Same. | yes, draw a longer straight, or make the radius or the step smaller |
| `<p> is bent: the open corner of its frame cannot be Stepped, set its Joint to Miter.` | `folded_bent.py:_refuse_stepped` | The open corner of a closed frame with a bent piece has a Stepped joint. | Same. | yes, set the Joint of the open corner to Miter |
| `The bar goes through itself with the bends of <pieces>.` | `folded_bent.py:_joined` | Two parts of the bar are in the same place. | Panel message after the preview; bar in error on recompute. | yes, change the path |
| `<p> is folded into <bar>: unfold that bar.`, `<cut> is not up to date: recompute it, and check its sketch and values.`, `<cut> is on a side of <p> that does not follow its bend there: …`, `<cut> cuts <p> in places that are apart along it: …`, `<p> has cuts that are not made one on another: …`, `<p> does not unfold into one valid solid: check its cuts.`, `<p> is not bent any more.` | `folded_bar.py:make_unfolded_bar`, `unfolded_bent.py` | Unfold Bar of a bent piece with a cut that has no one place on its straight bar. The three about `<cut>` also in a Folded Bar, for a cut that touches a bend. | Status bar and Report view, nothing made; Unfolded Bar in error on recompute. In a Folded Bar, panel message, OK disabled; bar in error on recompute. | yes |
| `UnfoldError` messages (corner cannot unfold with its settings, interlock on no folded corner, two interlocks on one corner, corner without its object, bar that is not one valid solid) | `unfolded_geometry.py`, `folded_bar.py` | Radius, clearance or joint settings impossible, or cuts that break the solid. | Panel message; bar in error on recompute. | yes |
| `<bar>: its developed length (<l> mm) is longer than the stock length of the cut list (<s> mm).` | `folded_bar.py` | Developed length over `Stock Length` ([config](config.md)). | Report view warning. | yes |
| `MaxProFrame: <bar> does not follow its pieces: <error>` | `folded_bar.py:follow_new_pieces` | Observer could not relink a new piece to a Folded Bar, or to the Unfolded Bar of a bent piece. | Report view warning. | yes, recompute |
| `The tabs of the T joint between <a> and <b> do not fit: make them fewer or narrower.`, `There is no T joint between <a> and <b>: …`, `The faces of <a> and <b> are not the inner walls of an End Miter corner between them.`, `The fingers of the corner between <a> and <b> need an End Miter …` | `interlock_geometry.py`, `tab_interlock.py`, `tab_geometry.py`, `miter_finger_interlock.py`, `miter_finger_geometry.py` (`InterlockError`) | Fingers or tabs do not fit, wrong faces, or no joint there. | Interlock panel refusal; transaction aborted; or piece in error with the message (`miter_finger_interlock.py` docstring). | yes |
| `The interlock <label> lost the face of <piece> it was made on.` | `tab_interlock.py:tab_faces`, `miter_finger_interlock.py:interlock_faces` | The face is no longer on the plane remembered. | Piece in error, with the shape under it. | yes |

The full list of the Folded Bar messages is the
[failure catalogue](../features/folded-bars/flows.md#failure-catalogue); which refusal the Interlock panel shows is in
[joints flows](../features/joints/flows.md#pick-two-faces-and-work-out-the-kind).

### Parametric line ([parametric line](../features/parametric-line/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `<label>: the custom direction is a zero vector.`, `<label>: the length must be greater than zero.`, `<label> broken !` | `parametric_line.py:ParametricLine.execute` | Invalid direction, length or vertices. | Report view error. A zero vector or a length of 0 or less empties the line's shape; `<label> broken !` (a vertex that no longer resolves) keeps the old shape. | yes |
| `Close the open task panel before creating or editing a parametric line.` | `parametric_line.py` | Another task panel is open. | Report view warning; nothing opens. | yes |

### Libraries, DXF and ZIP ([libraries](../features/libraries/README.md), [threat model](../security/threat-model.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Error loading libraries: <error>`, `Error loading library '<name>': <error>` | `library_manager_dialog.py` (`refresh_libraries`, `_on_library_selection_changed`) | A catalog that cannot be read: malformed JSON, too large, not a regular file, or a symlink out of its folder. | The reason in the status line; the library selected before stays. | yes |
| `The folder library registry cannot be read, so folder libraries are hidden until it is repaired: <error>` | `library_manager.py:REGISTRY_PROBLEM`, `library_manager_dialog.py:ProfileLibraryManagerDialog._show_library_notices` | `.registry/folders.json` corrupt, too large or unreadable. | Notice under the library list, and once per manager in the Report view (with `MaxProFrame: ` before it). Creating, registering and saving folder libraries are refused with the same reason. | yes, repair the file |
| `Folder library '<name>' in '<folder>' is listed as '<name> (<folder>)' because another library already uses that name.` | `library_manager_dialog.py:ProfileLibraryManagerDialog._renamed_library_notice` | Two libraries with one name. | Notice under the library list and tooltip of the library. | yes, rename one |
| `Could not create / import / export / register / duplicate / unregister / delete library …: <error>` | `library_manager_dialog.py` | The matching `library_manager.py` or `library_archive.py` operation failed. | The reason in the status line; the operation is not applied. | yes |
| `Cannot recalculate weights for: <family>/<size>, … Duplicate without weight recalculation to preserve nominal weights.` (from a source that is no folder library: `Cannot recalculate weights for unsupported complex families: …`) | `library_manager.py:LibraryManager.duplicate_library` | A family without a weight formula (T-Slot, V-Slot), or a section refused or unreadable, whose reason follows its size. Names the first three. | `Could not duplicate library '<name>': …` in the status line; nothing is left on disk. | yes, duplicate without recalculating |
| `File '<name>' is larger than the 64 MiB limit.`, `File '<name>' is not a regular file.` | `file_limits.py` (`FileTooLarge`, `NotARegularFile`) | A library JSON or DXF file over `MAX_FILE_BYTES`, or a FIFO or device. | After the text of the operation: `Could not import DXF: …`, `Error loading library …`, `Could not register folder library: …`. In the registry, the notice above. | no (fix the file) |
| `Error saving library: <error>` | `library_manager_dialog.py` | Write failed. | The reason in the status line; unsaved edits stay in the dialog. | yes |
| ZIP refusals: `Unsafe archive path: …`, `Archive member count exceeds limit.`, `Archive member expanded size exceeds limit.`, `Archive expanded size exceeds limit.`, `Actual expanded size exceeds limit.`, `ZIP root must contain library.json.`, `Archive must contain exactly the catalog and declared assets.`, `Duplicate, special, encrypted or unsupported ZIP member.` | `library_archive.py` | Hostile or malformed ZIP. | `Could not import library: …` in the status line; nothing is written. | no (fix the file) |
| DXF refusals: `Unsupported binary DXF; export an ASCII DXF`, `DXF requires closed 2D polylines`, `Unknown DXF units; explicit unit override required`, `Native DXF API unsupported in this FreeCAD runtime` | `dxf_section_import.py` | Unsupported or malformed DXF, or FreeCAD without the API. | `Could not import DXF: …` in the status line. | yes for units, else fix the file |
| `Section asset '<file>' was refused: <reason>.` | `section_asset_guard.py` (`SectionAssetRefused`) | The section file is not one MaxProFrame opens: see the reasons below. | Depends on who needs the section: [use a section file](../features/libraries/flows.md#use-a-section-file). FreeCAD never opens the file. | no (fix the file) |
| `Section asset '<file>' cannot be read: <error>.` | `section_asset_guard.py` (`SectionAssetUnreadable`) | Missing file, permissions or I/O. | The same places. | yes, once it can be read |
| `XML with a DTD or entity declarations is not read`, `XML not read: …` | `safe_xml.py` | A `Document.xml` with a DTD or entities, or malformed. | For a section, the refusal `Document.xml is malformed or declares a DTD or entities` instead. For a project, inside the `saved visibility` warning of [opening a document](#opening-a-document-recompute-and-observers). | no (fix the file) |
| `Invalid asset path: <error>` | `library_manager_dialog.py` (from `section_library.py:resolve_and_validate_asset_path`) | Section asset path escapes the library root. | The reason in the status line, or in the profile editor while it is up. | no |
| Section capture refusals, for example `Source sketch has conflicting or malformed constraints`, `Captured sketch still has external geometry links`, `Asset file already exists` | `section_capture.py` (`capture_section_sketch`, `save_section_asset`) | Sketch not usable as a section, or asset path conflict. | The section is not saved; the review shows `Could not add section: …` (`library_manager_dialog.py`). | yes, fix the sketch |
| `Failed to open section for editing: <error>`, `Failed to apply section edit: <error>` | `library_manager_dialog.py` (`_on_edit_section`, `apply_section_edit`) | The section file is refused, unreadable or missing, or the edited sketch is no valid section. | The reason in the profile editor. | yes |

Reasons of a refused section (`section_asset_guard.py`; the checks behind them are in
[where untrusted input is validated](../features/libraries/README.md#where-untrusted-input-is-validated)):

- The archive: `not a valid FCStd archive`, `more than 4096 archive members`, `member <m> is larger than 64 MiB`,
  `archive expands to more than 256 MiB`, `member <m> is duplicated, encrypted or uses an unsupported compression`,
  `member <m> has another name in its local header`, `data precedes the first archive member`, `no Document.xml`,
  `Document.xml is not the first archive member`.
- `Document.xml`: `… is not UTF-8`, `… uses XML namespaces`, `… is malformed or declares a DTD or entities`.
- What it holds: `contains a <type> object`, `contains no sketch`, `contains Python objects`, `links to other documents`.

### Output ([output](../features/output/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Enter a first letter: A to Z only.` and other ID option checks | `populate_ids_tool.py` | Invalid numbering options. | Panel message; nothing written. | yes |
| `Unknown numbering type '<value>'. Valid: …`, `Unknown numbering scheme '<value>'. Valid: …` | `populate_ids.py:populate_ids` (`_utils.py:check_choice`) | A script gives an unknown key. | `ValueError`; no ID is written. | yes |
| `<title>: <error>` | `create_edit_balloons_tool.py:apply_in_transaction` | Balloon or Piece Table creation or refresh failed. | Report view error and 10 s status-bar message; transaction aborted. | yes |
| `No active document` | `utilities.py:ExportTechDrawCommand.Activated` | Export without a document. | Exception (the command is inactive without a document, `IsActive`). | yes |

The remaining Output messages (Piece Table, balloons, Reset IDs and the piece longer than the stock of the cut list) are catalogued in [output flows](../features/output/flows.md#messages).

### Profile pattern ([profile pattern](../features/profile-pattern/README.md))

Catalogued with the flow that raises each message in [profile pattern flows](../features/profile-pattern/flows.md#error-messages).

### Arguments of the make_ functions

For scripts and agents ([scripting](../scripting.md)). They are `ValueError`, in English, and name the valid options; the
adapter gives them to an agent as `invalid_params`. The panels pass checked values, so a user does not see them.

| Message | Raised in | Cause |
|---|---|---|
| `No object named or labelled '<ref>' in document '<doc>'. Valid: …` (`Closest: …` with more than 10 objects) | `_utils.py:resolve_object` | No object has that Name or Label. |
| `Label '<ref>' names <n> objects in document '<doc>': …. Pass one of their Names.` | `_utils.py:resolve_object` | A Label shared by several objects. |
| `Expected a document object or its Name, got <type>: …`, `No document to find object '<ref>' in: pass the document or open one.` | `_utils.py:resolve_object` | `None`, a number or bytes; or no document. |
| `'<sub>' is not an edge of <object>. Valid: Edge1..Edge4` (also `a face`, `a vertex`, `a sub-element`) | `_utils.py:check_subelement` | The object has no such element. |
| `<object> has no shape to take '<sub>' from: recompute it first.`, `'<sub>': <object> has no sub-object '<path>'.` | `_utils.py:check_subelement` | An object not recomputed, or a wrong path into a Part or Link. |
| `Unknown <what> '<value>'. Valid: …` (`Closest: …` with more than 10 options) | `_utils.py:check_choice` | A value outside a list: a family, size, material, mode, joint, property. |
| `<object> is a container: …`, `<object> is not a path …`, `<object> <edge> is curved: profiles follow straight edges and circular arcs only.`, `dims of a '<family>' section need: …`, `parent … is not a Part or group.` and others | `profile_factory.py` | Arguments of `make_profile`. |
| `<bar> is not a Folded Bar.`, `A Folded Bar needs tube pieces: none given.`, `<n> corner settings expected, <n> given` | `folded_bar.py`, `interlock.py` | Arguments of the Folded Bar functions and `make_interlock`. |
| `Unknown finger settings: …; give …`, `Unknown tab settings: …; give …` | `miter_finger_interlock.py`, `tab_interlock.py` (`_unknown_settings`) | A setting that is none of the Interlock. |
| `expected one face name such as 'Face3', got …` | `drill_hole.py:_checked_face` | More or fewer than one face. |
| `Expected one vertex name, such as 'Vertex1' or ['Vertex1'], got …` | `parametric_line.py:_vertex` | More or fewer than one vertex. |

What each function checks, and what a failed one leaves in the document:
[cutouts and holes](../features/cutouts-and-holes/flows.md#checks-of-the-make_-functions),
[joints](../features/joints/flows.md#checks-of-the-make_-functions),
[folded bars](../features/folded-bars/flows.md#checks-of-the-make_-functions). Those of the IDs and the BOM are in
[output flows](../features/output/flows.md#messages).

## Open questions

- Should `FrameForgeException` derive from `Exception` like the other domain errors, so generic handlers catch it?
  (owner: sclMAX)
- Should errors get stable codes (for support and translations), or are messages enough? (owner: sclMAX)
