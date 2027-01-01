---
title: Recompute and observers
owner: sclMAX
sources:
  - freecad/maxproframe/recompute_gate.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/proxy_restore.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/qt_lifetime.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/utilities.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/interlock_highlight.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/create_extruded_cutout_tool.py
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/create_interlock_tool.py
  - freecad/maxproframe/create_profile_pattern_tool.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/library_manager_dialog.py
verified: a65d5221
status: current
---

# Recompute and observers

The runtime machinery the features share. It has no document objects of its own. It covers:

- **Recompute gate.** A task panel's own recompute pumps Qt events. Without the gate, a timer, a click or a key
  could start an OCC boolean in the middle of that recompute, and FreeCAD would freeze. The gate queues that work
  and runs it once the recompute returns (`recompute_gate.py` module docstring).
- **Shared document and selection observers.** They are installed the first time an object type needs them and
  removed when the last document closes (`observers.py` module docstring).
- **PieceFollower.** The base class of the observers that relink an object to the newest piece built on a piece
  at the next recompute, with or without the GUI (`observers.py:PieceFollower`).
- **View restore.** Gives the objects of a document saved without the GUI their MaxProFrame view providers when the
  document opens in the GUI (`view_restore.py:restore_view`).
- **Project repair.** Gives the pieces of a project saved while MaxProFrame was not loaded their proxies back, while the
  workbench is active (`proxy_restore.py:ProjectRepair`, `restore_proxies`). See
  [flows](flows.md#a-project-saved-without-the-workbench-is-repaired).
- **Message helpers.** The text of a piece in error, and the ways a panel shows it, colors it and scrolls to it
  (`error_messages.py`).
- **Qt wrapper lifetime guards.** They stop PySide wrappers from outliving the Qt objects they wrap, which ends in a
  SIGSEGV (`qt_lifetime.py`).
- **Recompute MaxProFrame objects command.** `MaxProFrame_RecomputeFrameForgeObjects`, shortcut `M, R`
  (`utilities.py:RecomputeFrameForgeObjectsCommand`).

**Workbench hooks.** `init_gui.py:MaxProFrame.Activated` installs the document observer of the project repair and
`Deactivated` removes it (`proxy_restore.py:project_repair`). They do nothing else: the lifetime of the shared observers
follows the open documents, not the active workbench (see [states](states.md#shared-observer-lifetime-per-key)).

> Inferred: the shared observers are not tied to workbench activation on purpose. The objects that need them can sit
> in a document while another workbench is active, and the Addons#220 review asked for installation "from
> Initialize() (GUI) or on first use" (`odd/tasks/addons-220-review.md`, S2). To be confirmed by the owner.

## Components (C4 level 3)

```mermaid
flowchart TB
    subgraph wb["MaxProFrame workbench (inside the FreeCAD process)"]
        gpan["Gated panels: End Miter, Extend / Cut, Notch, Drill Hole"]
        gate["RecomputeGate"]
        opan["Panels with their own guard: Folded Bar, Interlock, Profile Pattern"]
        prox["Proxies: TrimmedProfile, FoldedBar, ProfilePattern, ViewProviderInterlock"]
        reg["observers: ensure, remove_all, _INSTALLED"]
        td["Teardown"]
        pf["PieceFollower"]
        npo["NewPieceObserver"]
        nwo["NewestPieceObserver"]
        tpo["TrimPlacementObserver"]
        ts["TreeSelection"]
        vr["view_restore"]
        pr["ProjectRepair, restore_proxies"]
        hooks["init_gui: Activated, Deactivated"]
        em["error_messages"]
        qtl["qt_lifetime"]
        cmd["RecomputeFrameForgeObjectsCommand"]
    end
    fc["FreeCAD App / Gui signals (external)"]
    shb["PySide / shiboken6 (external)"]
    gpan -->|"hold / wait / defer"| gate
    prox -->|"ensure_observer / ensure_tree_selection"| reg
    prox -->|"onDocumentRestored"| vr
    vr -->|"view provider, Visibility"| fc
    hooks -->|"install / remove"| pr
    pr -->|"addDocumentObserver, Proxy"| fc
    pr -->|"restore_view"| vr
    gpan --> em
    opan --> em
    reg --> td
    reg -->|"addDocumentObserver, Selection.addObserver"| fc
    npo --> pf
    nwo --> pf
    reg --> npo
    reg --> nwo
    reg --> tpo
    reg --> ts
    gpan --> qtl
    opan --> qtl
    qtl -->|"isValid, invalidate"| shb
    cmd -->|"recompute_frame_objects"| fc
```

| Component | Responsibility | Code |
|---|---|---|
| RecomputeGate | Counts nested holds. While held, `wait(work)` queues work (equal work only once) and `defer(button)` keeps the last OK / Cancel / Apply pressed. When the outermost hold ends, it runs the queue in order and then the button; work queued again during that run joins the same run. | `recompute_gate.py:RecomputeGate` |
| Gated panels | Create the gate with their `_active` and run every preview recompute inside `hold()`. Previews, highlights, clicks, Remove and Flip go through `wait`; OK, Cancel and Apply go through `defer`; `clean()` calls `clear()`. | `create_end_miter_tool.py:EndMiterTaskPanel`, `create_extend_cut_tool.py:ExtendCutTaskPanel` (Notch inherits it: `create_notch_tool.py:NotchTaskPanel`), `create_drill_hole_tool.py` (`self._gate`) |
| Panels with their own guard | **Folded Bar:** queues work while any document recomputes (`_busy`) and resumes it from `_RecomputeEnd`. **Interlock:** refuses OK, Cancel and Apply while `_recomputing`. **Profile Pattern:** a `_pending` loop and `_defer`. | `create_folded_bar_tool.py:_RecomputeEnd`, `_wait`, `_run_waiting`; `create_interlock_tool.py:_busy`, `accept`, `reject`; `create_profile_pattern_tool.py:_update_preview`, `_defer` |
| Observer registry | `ensure(name, factory, selection=False)` installs one observer per name and replaces it when the factory differs (after `importlib.reload`). `remove_all` removes everything. The registry survives a reload of `observers.py` itself. | `observers.py:ensure`, `remove_all`, `_INSTALLED`, `_TEARDOWN` |
| ProjectRepair | One instance, `project_repair`, outside the registry and its teardown: the workbench installs and removes it. It looks at each open document from the event loop, waits while the document is busy (every 500 ms, `RETRY`), repairs it with `restore_proxies`, attaches the view providers and tells the user. | `proxy_restore.py:ProjectRepair`, `restore_proxies`, `_restore_views` |
| Teardown | Added after every other observer. When the last open document closes, it removes them: with the GUI from the event loop, without it at once (but not itself). | `observers.py:Teardown`, `_teardown_last`, `_remove_all_without_documents` |
| PieceFollower | Marks a document when something may change which piece is the newest. It runs `follow(doc)` once in that document's next recompute, and only when the document `concerns` the follower: before the recompute starts (`slotBeforeRecomputeDocument`, with the GUI and on FreeCAD 26.3). On FreeCAD 1.1.4 under `freecadcmd` that slot never fires, so it follows at the first `slotRecomputedObject` of the document recompute instead, then recomputes once, at `slotRecomputedDocument`, the followers that recompute left touched and the objects using them. A per-recompute mark (`_followed`) keeps it to once per recompute and clears itself when a recompute ends without `slotRecomputedDocument`. | `observers.py:PieceFollower`, `PIECE_LINKS`, `is_piece_on_another`, `_recompute_touched_followers` |
| NewPieceObserver | Has every Folded Bar fold the newest piece of each of its tubes, and the Unfolded Bar of a bent piece unfold its newest one (`BentPiece`). Key `folded_bar.NewPieceObserver`. | `folded_bar.py:NewPieceObserver`, `follow_piece`, `ensure_observer` |
| NewestPieceObserver | Has every pattern follow the newest piece and show it after Undo / Redo. Key `profile_pattern.NewestPieceObserver`. | `profile_pattern.py:NewestPieceObserver`, `ensure_observer` |
| TrimPlacementObserver | Touches the trims that a moved Part concerns, reads the in-memory face memory again after Undo / Redo (but for a cut to a bent target whose link that step did not set: `_link_untouched`), and drops what is kept by object name: the sections of a profile whose shape changes (`miter_geometry.py:SECTIONS`), and everything of a deleted object or closed document. Key `trimmed_profile.TrimPlacementObserver`. | `trimmed_profile.py:TrimPlacementObserver`, `remember_target_faces`, `ensure_observer` |
| TreeSelection | Selection and document observer that draws the overlay of the Interlock selected on its own. Key `interlock_highlight.TreeSelection`, installed with `selection=True`. | `interlock_highlight.py:TreeSelection`, `ensure_tree_selection` |
| view_restore | `restore_view(*objs)` gives each object opened without its MaxProFrame view provider the one its factory gives it (`VIEW_PROVIDERS`), shown or hidden as the file saves it. Does nothing without the GUI, or to an object that has its view provider. See [states](states.md#view-of-an-object-opened-in-the-gui). | `view_restore.py:restore_view`, `saved_visibility`, `replaced` |
| error_messages | Shared texts and labels of the panels. See [message helpers](#message-helpers). | `error_messages.py` |
| qt_lifetime | `keep_alive_until_destroyed` keeps a Python-owned top-level widget until Qt emits `destroyed`, then invalidates its wrapper. `invalidate_wrapper_on_destroy` invalidates a loader-built widget's wrapper on `destroyed`. `release_layout_item_wrappers` drops the wrappers of layout items. `is_alive` checks a wrapper. | `qt_lifetime.py` |
| RecomputeFrameForgeObjectsCommand | Calls `recompute_frame_objects()` on the active document and prints a count per label. That function walks `doc.Objects`: for each profile, trim or cutout / drill hole, it first recomputes the matching objects in `OutList`, then calls `obj.recompute()`, once per object. The command is active while a document is open. Scripts call `recompute_frame_objects(doc=...)` themselves ([scripting](../../scripting.md)). | `utilities.py:RecomputeFrameForgeObjectsCommand`, `_utils.py:recompute_frame_objects`, `is_profile`, `is_trimmedbody`, `is_extrudedcutout` |

Who installs the shared observers:

| Observer | Installed by | Code |
|---|---|---|
| TrimPlacementObserver | `TrimmedProfile.__init__`, `onDocumentRestored`; the End Miter panel before it measures its members, when no trim may exist yet to install it | `trimmed_profile.py:ensure_observer`, `create_end_miter_tool.py:EndMiterTaskPanel.analysis` |
| NewPieceObserver | `FoldedBar.__init__`, `onDocumentRestored`, which also mark the document; for the bar of a bent piece, `make_unfolded_bar`, and `UnfoldedBar.onDocumentRestored`, which also marks it | `folded_bar.py:ensure_observer().wait(obj.Document)` |
| NewestPieceObserver | `ProfilePattern.__init__`, `onDocumentRestored`, which also mark the document | `profile_pattern.py:ensure_observer().wait(obj.Document)` |
| TreeSelection | `ViewProviderInterlock.attach`, `interlock_highlight.panel_opened` | `interlock.py:ViewProviderInterlock.attach`, `interlock_highlight.py:panel_opened` |

**Without the GUI** the registry works the same: `ensure` needs `App.addDocumentObserver` only, and a scripted Folded
Bar, pattern or trim installs its observer as in the GUI. The one selection observer, `TreeSelection`, is installed by a
view provider or a panel, so never under `freecadcmd`. What differs is when a `PieceFollower` follows on FreeCAD 1.1.4
([states](states.md#piecefollower-document-mark-per-follower-per-document)) and how the teardown ends
([states](states.md#teardown-observer)).

**Panel-scoped observers** are not in the registry. Each one is added and removed by the panel or helper that owns it:

| Observer | Added | Removed | Code |
|---|---|---|---|
| A task panel as a selection observer | Right after `Gui.Control.showDialog` | `clean()` | e.g. `create_extend_cut_tool.py:show_panel` / `ExtendCutTaskPanel.clean`, `create_end_miter_tool.py:CreateEndMiterCommand.Activated` / `EndMiterTaskPanel.clean` |
| `CreateProfileTaskPanel` as a document observer: it shows its failures again when a document is recomputed or undone | `open`; `_resume` after an OK that failed | `_stop_observing`, from `clean` | `create_profiles_tool.py:CreateProfileTaskPanel.slotRecomputedDocument` |
| `_RecomputeEnd` | `FoldedBarTaskPanel._resume_later` | `_stop_watching`, from `_resume` or `clean` | `create_folded_bar_tool.py` |
| `_DepthAfterSketch` (GUI document observer) | Its constructor, which keeps itself in the class-level set `_listening` | `stop()`, on `slotResetEdit` of its sketch or `slotDeletedDocument` | `create_extruded_cutout_tool.py:_DepthAfterSketch` |
| `_SectionEditGuiObserver` (GUI document observer) | Library manager, when a section is opened for sketch editing | `_restore`, or the dialog when it stops watching (`_detach_sketch_edit_watcher`: `detach` + `removeDocumentObserver`) | `library_manager_dialog.py:_SectionEditGuiObserver` |

## Message helpers

The ways an error reaches the user, and the text of each error, are in the
[error catalog](../../operations/errors.md#how-errors-reach-the-user). These are the helpers behind them
(`error_messages.py`):

| Helper | What it does | Used by |
|---|---|---|
| `failures(objects)` | One line per object that failed to recompute: `<Label>: <status>`, or the status alone when it already starts with the label. Empty when all are valid | The panels that import it as `_failures`: End Miter, Extend / Cut, Notch, Drill Hole, Cutout / Hole, Folded Bar, Profile Pattern |
| `show_failures(label, objects)` | The same lines in a label, the first `MAX_SHOWN` (3), then "{} more in error". Hides the label when all are valid | `create_profiles_tool.py` (Create Profile and Edit Profile) |
| `color_errors(label)` | An orange that can be read on the light or dark background of the theme | `create_profiles_tool.py`, `create_profile_pattern_tool.py`, `custom_profile_editor.py`, `dxf_section_dialog.py` |
| `tell(text, label=None)` | What stopped an action without leaving a piece in error. With a label: shown there, scrolled to, and written to the Report view as a message. Without one: `PrintError`, which FreeCAD also shows as a notification | `create_profiles_tool.py`, `custom_profile_editor.py`, `library_manager_dialog.py` |
| `bring_into_sight(label, editing=False)` | Scrolls the panel to the label, or makes its dialog tall enough. Keeps following while the panel is laid out, until the user scrolls or the text is hidden (`_Scroller`). With `editing`, the spin box being typed in stays in sight first | `tell`; the Extend / Cut, Notch and Drill Hole messages; the warning of the Cutout / Hole depth panel, through `DrillHoleTaskPanel._tell` |
| `axis_reached(name, edge, run, section)` | The text for a section that reaches the axis of a bend | [Profiles](../profiles/states.md#errors-that-make-a-profile-invalid) |

`create_extend_cut_tool.py:show_panel`, which also opens Notch, Drill Hole and Cutout / Hole, scrolls to a message or
warning the panel opens with.

## Data

This feature has no `data.md` because it stores nothing. The gate queue, `_INSTALLED`, `_TEARDOWN`,
`PieceFollower._waiting` and `_followed`, `ProjectRepair._waiting` and `_told`, the saved visibility read last (`view_restore.py:_saved`) and
`qt_lifetime._pinned` all live in memory only. They are never written to a document or
to the preferences. The in-memory face memory of `TrimPlacementObserver` belongs to cuts and is described in
[cuts data](../cuts/data.md).

## Depends on / used by

- Uses: FreeCAD document and selection observer APIs (`App.addDocumentObserver`, `Gui.Selection.addObserver`,
  `Gui.addDocumentObserver`), `Gui.Control` for deferred buttons, the `QtCore.QTimer.singleShot` event loop, and
  `shiboken6.isValid` / `invalidate`. See [system context](../../architecture/c4-context.md).
- Used by:
  - [cuts](../cuts/README.md): gated End Miter, Extend / Cut and Notch panels; `TrimPlacementObserver`.
  - [cutouts and holes](../cutouts-and-holes/README.md): gated Drill Hole panel; `_DepthAfterSketch`.
  - Every feature with document objects of its own calls `restore_view` from `onDocumentRestored`: see
    [states](states.md#view-of-an-object-opened-in-the-gui).
  - [folded bars](../folded-bars/README.md): `NewPieceObserver`; the panel's own guard.
  - [profile pattern](../profile-pattern/README.md): `NewestPieceObserver`; the panel's own guard.
  - [joints](../joints/README.md): `TreeSelection`; the Interlock panel's own guard.
  - [profiles](../profiles/README.md), [parametric line](../parametric-line/README.md),
    [libraries](../libraries/README.md) and [output](../output/README.md): `qt_lifetime` (`create_profiles_tool.py`,
    `edit_profile_tool.py`, `parametric_line_panel.py`, `library_manager_dialog.py`, `populate_ids_tool.py`,
    `create_bom_tool.py`, `create_link.py`), and the [message helpers](#message-helpers) in profiles, libraries and output.
- Errors these components print are listed in the [error catalog](../../operations/errors.md). This feature adds
  "MaxProFrame: observer not removed: …" to the Report view log (`observers.py:_quietly`), two messages of
  [view restore](states.md#view-of-an-object-opened-in-the-gui) and those of the
  [project repair](flows.md#a-project-saved-without-the-workbench-is-repaired). Terms are defined in
  the [glossary](../../glossary.md).

## Open questions

1. Should the gated panels (End Miter, Extend / Cut, Notch, Drill Hole) also wait for recomputes they did not
   start? The Folded Bar and Interlock panels already check every open document (`_busy`).
   TBD (owner: sclMAX). See [states, finding 2](states.md#findings).
2. Should `MaxProFrame_RecomputeFrameForgeObjects` cover Folded Bars, patterns, interlocks and parametric lines?
   Should it run as one document recompute, so that the `PieceFollower` relinks run first? TBD (owner: sclMAX).
   See [flows](flows.md#recompute-maxproframe-objects-command).
3. Is it intended that the Interlock panel ignores an OK, Cancel or Apply pressed during its recompute, where the
   gated panels defer it? TBD (owner: sclMAX).
4. Should the End Miter, Folded Bar, Interlock and Profile Pattern panels also scroll to a new message, as Extend / Cut
   and Drill Hole do? TBD (owner: sclMAX). See [states, finding 8](states.md#findings).

## See also

[States](states.md) · [Flows](flows.md) · [Architecture decisions](../../adr/) · [Docs map](../../README.md)
