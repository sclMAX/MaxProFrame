---
title: Error catalog
owner: sclMAX
sources:
  - freecad/maxproframe/frameforge_exceptions.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/miter_geometry.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/interlock_geometry.py
  - freecad/maxproframe/miter_finger_interlock.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/parametric_line.py
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/safe_xml.py
  - freecad/maxproframe/create_*_tool.py
  - freecad/maxproframe/populate_ids_tool.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/ff_tools.py
verified: 0e7f30c
status: current
---

# Error catalog

MaxProFrame has no error codes. An error is an exception class plus a translated message, and what the user sees
depends on where it is caught. This page lists the classes, the ways errors reach the user, and the main messages
by area. The exact text of every message is in the source (and in the `.ts` catalogs); the tables quote the main ones.

## Exception classes

| Class | Base | Raised in | Meaning |
|---|---|---|---|
| `FrameForgeException` | `BaseException` | `frameforge_exceptions.py`; raised by `drill_hole.py`, `extruded_cutout.py`, `create_extruded_cutout_tool.py` | Invalid input of a Cutout / Hole or Drill Hole (no face, face square to the axis, too many holes). |
| `MiterError` | `RuntimeError` | `miter_geometry.py`; raised by `miter_geometry.py` and `trimmed_profile.py` | An End Miter, Extend / Cut or Notch cannot be built. |
| `ChainError` | `ValueError` | `folded_chain.py` | The selected profiles do not form a foldable chain. |
| `UnfoldError` | `ValueError` | `unfolded_geometry.py`; raised by `unfolded_geometry.py`, `folded_bar.py` | A folded corner cannot unfold with its settings. |
| `InterlockError` | `ValueError` | `interlock_geometry.py`; built by `miter_finger_geometry.py`, `miter_finger_interlock.py` | Fingers or tabs do not fit, or the faces make no joint. |
| `ValueError`, `FileExistsError`, `FileNotFoundError` | built-in | `library_manager.py`, `section_library.py`, `library_archive.py`, `dxf_section_import.py`, `section_capture.py`, `safe_xml.py`, `profile.py`, `populate_ids.py` | Invalid library data, files or parameters. |

`FrameForgeException` derives from `BaseException`, not `Exception`, so handlers written as `except Exception`
(for example `create_edit_balloons_tool.py:apply_in_transaction`, `create_profiles_tool.py:CreateProfileTaskPanel.accept`)
do not catch it. `extruded_cutout.py:ExtrudedCutout.execute` and `create_extruded_cutout_tool.py` catch it by name.

> Inferred: the `BaseException` base is inherited from FrameForge (the class name says so) rather than chosen; see
> Open questions.

## How errors reach the user

| Channel | Mechanism | Example |
|---|---|---|
| Object in error | An exception in a FeaturePython `execute` leaves the object invalid; FreeCAD shows it in the tree and its status string holds the message. Panels read it back with `obj.isValid()` and `obj.getStatusString()` (`create_end_miter_tool.py:_failures`: "A miter that fails to recompute does not raise: its status tells"). | `MiterError` in `TrimmedProfile.execute` |
| Panel message, OK disabled | Task panels collect problems and show them in the panel; OK stays disabled until they are fixed. | `create_folded_bar_tool.py` `_check` / `problems`; `create_interlock_tool.py` `_refusal`; `populate_ids_tool.py:_show_message` |
| Text in the open panel | `error_messages.py:tell` with a label: shown there and written once to the Report view, without a notification. | `create_profiles_tool.py`, `custom_profile_editor.py`, `dxf_section_dialog.py` (`label_errors`); `library_manager_dialog.py:_tell` (status line, or the profile editor while it is up) |
| FreeCAD notification | `error_messages.py:tell` without a label, when no panel is open: `App.Console.PrintError` notifies and writes to the Report view. | `create_profiles_tool.py:CreateProfileTaskPanel._finalize_accept`, once OK has closed the panel |
| Modal dialog | `QMessageBox`, only when the user must decide something or loses changes. | `library_manager_dialog.py` (unsaved changes, deletions, a section edit closed with its changes lost), `custom_profile_editor.py` |
| Report view | `App.Console.PrintError` / `PrintWarning`. | `parametric_line.py:ParametricLine.execute`, `trimmed_profile.py`, `folded_bar.py` |
| Status bar | `show_status`, 10 s (`STATUS_TIMEOUT_MS = 10000`). | `create_edit_balloons_tool.py:apply_in_transaction` |

Commands run their change inside one document transaction and abort it on failure, so a refused operation leaves the
document as it was (`create_profiles_tool.py:CreateProfileTaskPanel.accept` calls `abortTransaction`;
`create_edit_balloons_tool.py:apply_in_transaction`: "a failure leaves `doc` as it was").

## Catalog

"Recoverable" means the user can fix the input and retry in the same session without losing work.

### Workbench start and preferences

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `MaxProFrame: <module> is not available: <error>` | `init_gui.py:MaxProFrame.Initialize` | `PartGui`, `SketcherGui` or `PartDesignGui` failed to import. | Report view warning; the workbench opens without that module's borrowed commands. | yes (FreeCAD install issue) |
| `MaxProFrame: could not migrate the legacy preferences: <error>` | `ff_tools.py:_migrate_legacy_preferences` | Copy from `Preferences/MaxProFrame` failed. | Report view warning; preferences keep working; retried next session. | yes |

### Profiles ([profiles](../features/profiles/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Failed to create profile: <error>` | `create_profiles_tool.py:CreateProfileTaskPanel.accept` | Any exception while creating profiles. | The text in the panel while it is open, else a FreeCAD notification; once in the Report view. The transaction is aborted and imported sketches of the session are removed; an open panel keeps working and the next change makes the previews again. | yes |
| `RadiusLarge …`, `RadiusSmall … cannot exceed Thickness …`, `Unknown V-Slot H/W`, `LipLength property missing for C profile` | `profile.py` (section builders) | Profile parameters out of range or unknown size. | Profile in error after recompute. | yes, fix the property |
| `<label>: its CustomProfile link could not be turned into a global one.` | `_utils.py:restore_custom_profile_link` | A document saved with a local `CustomProfile` link could not be migrated on open. | Report view warning; the document still opens. | yes |

### Cuts ([cuts](../features/cuts/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `<tool>: the profile section is not a closed face and cannot be extended.` | `miter_geometry.py` | Open section. | Object in error; panel shows it. | yes |
| `<tool>: the joint is too far to extend the profile (<n> mm, limit <m> mm).` | `miter_geometry.py` | Extension longer than `EXTENSION_LIMIT` (10) section diagonals. | Object in error; panel shows it. | yes |
| `End Miter: profiles overlap in the same direction.`, `End Miter: the profile does not cross its own path.` | `miter_geometry.py` | Degenerate joint. | Object in error. | yes |
| `<profile>: the side to keep is not clear: this cut would leave it going through <target>. Choose the side with Flip side.` | `trimmed_profile.py:TrimmedProfile._extend_cut` | `KeepEnd` is Auto, the target is a whole profile near the middle, and the piece Auto keeps would go through it. | Object in error, with its last shape; panel message. | yes, Flip side (`KeepEnd` Start or End) |
| `Extend / Cut: the target plane is parallel to the profile axis.` | `trimmed_profile.py` | Target face parallel to the profile. | Object in error; panel message. | yes |
| `Notch: the gap of <g> mm cannot be applied to <target>.` | `trimmed_profile.py` | OCC offset of the target failed at every tolerance. | Object in error. | yes, change the gap |
| `<label>: no trimming face cuts the profile, it is left uncut.` | `trimmed_profile.py` | Boundary does not reach the profile. | Report view warning; shape left uncut. | yes |
| `<label>: the target does not cross the profile, there is no side to choose.` | `create_extend_cut_tool.py` | Keep-end choice impossible. | Panel message. | yes |

### Cutouts and holes ([cutouts and holes](../features/cutouts-and-holes/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Cutout / Hole: no face to cut.` / `… <body> no longer has the face <face>.` | `extruded_cutout.py:cut_face` | Face missing after the body changed. | Panel warning; on recompute `cut_face` runs before the `try` of `ExtrudedCutout.execute`, so the cutout fails its recompute (error mark on the object). | yes, pick the face again |
| `Cutout / Hole: the pattern makes <n> cutouts, at most 1000.` | `extruded_cutout.py:pattern_offsets` | Pattern too large (`MAX_CUTOUTS`). | Report view error; panel message. | yes |
| `Cutout / Hole: the face is square to the profile axis, the pattern has no direction.` | `extruded_cutout.py:path_direction` | Pattern on an end face. | Panel warning when copies are asked for. | yes |
| `Cutout / Hole: the sketch is not parallel to the face …`, `… the pattern has no direction: its face does not go along the straight or bend.`, `… a cutout is past the end of its straight or bend: …` | `extruded_cutout.py:_bent_cut` | A cutout on a bent piece. | Object in error; panel warning. | yes |
| `No face selected. Please select a face.`, `Both a valid sketch and an object with a shape must be selected.` | `create_extruded_cutout_tool.py` (direct creation from a selection) | Wrong preselection. | Uncaught by the command. | yes |
| `Drill Hole: no face to drill.`, `… the face is square to the profile axis.`, `… <face> of <body> is not planar.` | `drill_hole.py` | Missing, end or curved face. | Object in error. | yes |
| `The face <face> of <piece> is curved: …`, `The face <face> of <piece> goes across the bent piece, …` | `bent_axis.py:bent_face_problem` | A curved face or an end of a bent piece; also a side that became curved. | Panel message, nothing is made (`ValueError` in a script). Object in error when its side changed. | yes, pick a flat side |
| `Drill Hole: a hole is past the end of its straight or bend: …` | `drill_hole.py:DrillHole.bent_centers` | Offset or pattern longer than the run on a bent piece. | Object in error; panel message. | yes |
| `Drill Hole: the path of <piece> has other straights and bends now. …`, `Cutout / Hole: the path of <piece> has other straights and bends now. …` | `extruded_cutout.py:runs_changed` | Lines or arcs were added to the path or taken away from it: the face may be another one. | Object in error; panel message. | yes: pick the face of the hole again; double-click the cutout and press OK |
| `Cutout / Hole: it is on another side of <piece> now. …` | `extruded_cutout.py:side_changed` | FreeCAD gave the face another number, or the sketch went to another run. | Object in error; panel message. | yes: double-click the cutout and press OK |
| `Cutout / Hole: the pattern goes along one straight or bend, …` | `extruded_cutout.py:_bent_cut` | A pattern on a bent piece with shapes of the sketch in more than one run. | Object in error; panel warning. | yes |
| `Cutout / Hole: the sketch cuts nothing of <piece>: …` | `extruded_cutout.py:ExtrudedCutout.execute` | The sketch is off the piece, or inside an older cutout. | On a bent piece, object in error and panel warning. On a straight one the object is valid: `fp.CutoutWarning`, panel warning and Report view warning. | yes |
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
| `Select at least two profiles that meet end to end.`, `More than two of the selected profiles meet at one point.`, `<p> is a <family> profile: only Square Hollow and Rectangular Hollow tubes can be folded.`, `<p> follows a curved path …` | `folded_chain.py` (`ChainError`) | Selection is not a foldable chain. | Folded Bar panel message, OK disabled. | yes |
| `UnfoldError` messages (corner cannot unfold with its settings, interlock on no folded corner, corner without its object) | `unfolded_geometry.py`, `folded_bar.py` | Radius, clearance or joint settings impossible. | Panel message; bar in error on recompute. | yes |
| `<bar>: its developed length (<l> mm) is longer than the stock length of the cut list (<s> mm).` | `folded_bar.py` | Developed length over `Stock Length` ([config](config.md)). | Report view warning. | yes |
| `MaxProFrame: <bar> does not follow its pieces: <error>` | `folded_bar.py` | Observer could not relink a new piece. | Report view warning. | yes, recompute |
| `The tabs of the T joint between <a> and <b> do not fit: make them fewer or narrower.`, `The faces of <a> and <b> are not the inner walls of an End Miter corner between them.` | `interlock_geometry.py`, `miter_finger_interlock.py` (`InterlockError`) | Fingers or tabs do not fit, wrong faces. | Interlock panel refusal; transaction aborted; or piece in error with the message (`miter_finger_interlock.py` docstring). | yes |

### Parametric line ([parametric line](../features/parametric-line/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `<label>: the custom direction is a zero vector.`, `<label>: the length must be greater than zero.`, `<label> broken !` | `parametric_line.py:ParametricLine.execute` | Invalid direction, length or vertices. | Report view error. A zero vector or a length of 0 or less empties the line's shape; `<label> broken !` (a vertex that no longer resolves) keeps the old shape. | yes |
| `Close the open task panel before creating or editing a parametric line.` | `parametric_line.py` | Another task panel is open. | Report view warning; nothing opens. | yes |

### Libraries, DXF and ZIP ([libraries](../features/libraries/README.md), [threat model](../security/threat-model.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Error loading libraries: <error>`, `Error loading library '<name>': <error>` | `library_manager_dialog.py` | Unreadable or invalid catalog (`library_manager.py` validation `ValueError`s). | The reason in the status line. | yes |
| `Could not create / import / export / register / duplicate / unregister / delete library …: <error>` | `library_manager_dialog.py` | The matching `library_manager.py` or `library_archive.py` operation failed. | The reason in the status line; the operation is not applied. | yes |
| `Error saving library: <error>` | `library_manager_dialog.py` | Write failed. | The reason in the status line; unsaved edits stay in the dialog. | yes |
| ZIP refusals: `Unsafe archive path`, `Archive member count exceeds limit.`, `Archive expanded size exceeds limit.`, `ZIP root must contain library.json.`, `Duplicate, special, encrypted or unsupported ZIP member.` | `library_archive.py` | Hostile or malformed ZIP. | `Could not import library: …` in the status line; nothing is written. | no (fix the file) |
| DXF refusals: `Unsupported binary DXF; export an ASCII DXF`, `DXF requires closed 2D polylines`, `Unknown DXF units; explicit unit override required`, `Native DXF API unsupported in this FreeCAD runtime` | `dxf_section_import.py` | Unsupported or malformed DXF, or FreeCAD without the API. | `Could not import DXF: …` in the status line. | yes for units, else fix the file |
| `XML with a DTD or entity declarations is not read`, `XML not read: …` | `safe_xml.py` | Library `.FCStd` `Document.xml` with DTD or entities, or malformed. | The reason from the calling operation, where it tells its errors. | no (fix the file) |
| `Invalid asset path: <error>` | `library_manager_dialog.py` (from `section_library.py:resolve_and_validate_asset_path`) | Section asset path escapes the library root. | The reason in the status line, or in the profile editor while it is up. | no |
| Section capture refusals, for example `Source sketch has conflicting or malformed constraints`, `Captured sketch still has external geometry links`, `Asset file already exists` | `section_capture.py` (`capture_section_sketch`, `save_section_asset`) | Sketch not usable as a section, or asset path conflict. | The section is not saved; the review shows `Could not add section: …` (`library_manager_dialog.py`). | yes, fix the sketch |

### Output ([output](../features/output/README.md))

| Message | Raised in | Cause | What the user sees | Recoverable |
|---|---|---|---|---|
| `Enter a first letter: A to Z only.` and other ID option checks | `populate_ids_tool.py` | Invalid numbering options. | Panel message; nothing written. | yes |
| `Invalid letter ID`, `Numeric IDs must be >= 1`, `Wrong numbering_scheme` | `populate_ids.py` | Invalid ID parameters. | Exception from the command. | yes |
| `<title>: <error>` | `create_edit_balloons_tool.py:apply_in_transaction` | Balloon or Piece Table creation or refresh failed. | Report view error and 10 s status-bar message; transaction aborted. | yes |
| `No active document` | `utilities.py:ExportTechDrawCommand.Activated` | Export without a document. | Exception (the command is inactive without a document, `IsActive`). | yes |

The remaining Output messages (Piece Table, balloons, Reset IDs and the uncaught `Can't fit` of the cut list) are catalogued in [output flows](../features/output/flows.md#messages).

### Profile pattern ([profile pattern](../features/profile-pattern/README.md))

Catalogued with the flow that raises each message in [profile pattern flows](../features/profile-pattern/flows.md#error-messages).

## Open questions

- Should `FrameForgeException` derive from `Exception` like the other domain errors, so generic handlers catch it?
  (owner: sclMAX)
- Should errors get stable codes (for support and translations), or are messages enough? (owner: sclMAX)
