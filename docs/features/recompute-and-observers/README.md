---
title: Recompute and observers
owner: sclMAX
sources:
  - freecad/maxproframe/recompute_gate.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/qt_lifetime.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/utilities.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/interlock_highlight.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/create_interlock_tool.py
  - freecad/maxproframe/create_profile_pattern_tool.py
verified: 0e7f30c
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
  before the next recompute (`observers.py:PieceFollower`).
- **Qt wrapper lifetime guards.** They stop PySide wrappers from outliving the Qt objects they wrap, which ends in a
  SIGSEGV (`qt_lifetime.py`).
- **Recompute MaxProFrame objects command.** `MaxProFrame_RecomputeFrameForgeObjects`, shortcut `M, R`
  (`utilities.py:RecomputeFrameForgeObjectsCommand`).

**Workbench hooks.** `init_gui.py:MaxProFrame` defines `GetClassName` and `Initialize` only. It has no `Activated`
or `Deactivated`, so switching workbenches installs and removes nothing. Observer lifetime follows the open
documents, not the active workbench (see [states](states.md#shared-observer-lifetime-per-key)).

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
        qtl["qt_lifetime"]
        cmd["RecomputeFrameForgeObjectsCommand"]
    end
    fc["FreeCAD App / Gui signals (external)"]
    shb["PySide / shiboken6 (external)"]
    gpan -->|"hold / wait / defer"| gate
    prox -->|"ensure_observer / ensure_tree_selection"| reg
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
    cmd -->|"obj.recompute()"| fc
```

| Component | Responsibility | Code |
|---|---|---|
| RecomputeGate | Counts nested holds. While held, `wait(work)` queues work (equal work only once) and `defer(button)` keeps the last OK / Cancel / Apply pressed. When the outermost hold ends, it runs the queue in order and then the button; work queued again during that run joins the same run. | `recompute_gate.py:RecomputeGate` |
| Gated panels | Create the gate with their `_active` and run every preview recompute inside `hold()`. Previews, highlights, clicks, Remove and Flip go through `wait`; OK, Cancel and Apply go through `defer`; `clean()` calls `clear()`. | `create_end_miter_tool.py:EndMiterTaskPanel`, `create_extend_cut_tool.py:ExtendCutTaskPanel` (Notch inherits it: `create_notch_tool.py:NotchTaskPanel`), `create_drill_hole_tool.py` (`self._gate`) |
| Panels with their own guard | **Folded Bar:** queues work while any document recomputes (`_busy`) and resumes it from `_RecomputeEnd`. **Interlock:** refuses OK, Cancel and Apply while `_recomputing`. **Profile Pattern:** a `_pending` loop and `_defer`. | `create_folded_bar_tool.py:_RecomputeEnd`, `_wait`, `_run_waiting`; `create_interlock_tool.py:_busy`, `accept`, `reject`; `create_profile_pattern_tool.py:_update_preview`, `_defer` |
| Observer registry | `ensure(name, factory, selection=False)` installs one observer per name and replaces it when the factory differs (after `importlib.reload`). `remove_all` removes everything. The registry survives a reload of `observers.py` itself. | `observers.py:ensure`, `remove_all`, `_INSTALLED`, `_TEARDOWN` |
| Teardown | Added after every other observer. When the last open document closes, it removes them: with the GUI from the event loop, without it at once (but not itself). | `observers.py:Teardown`, `_teardown_last`, `_remove_all_without_documents` |
| PieceFollower | Marks a document when something may change which piece is the newest. It runs `follow(doc)` once in that document's next recompute, and only when the document `concerns` the follower: before the recompute starts (`slotBeforeRecomputeDocument`, with the GUI and on FreeCAD 26.3). On FreeCAD 1.1.4 under `freecadcmd` that slot never fires, so it follows at the first `slotRecomputedObject` of the document recompute instead, then recomputes once, at `slotRecomputedDocument`, the followers that recompute left touched. A per-recompute mark (`_followed`) keeps it to once per recompute and clears itself when a recompute ends without `slotRecomputedDocument`. | `observers.py:PieceFollower`, `PIECE_LINKS`, `is_piece_on_another`, `_recompute_touched_followers` |
| NewPieceObserver | Has every Folded Bar fold the newest piece of each of its tubes. Key `folded_bar.NewPieceObserver`. | `folded_bar.py:NewPieceObserver`, `ensure_observer` |
| NewestPieceObserver | Has every pattern follow the newest piece and show it after Undo / Redo. Key `profile_pattern.NewestPieceObserver`. | `profile_pattern.py:NewestPieceObserver`, `ensure_observer` |
| TrimPlacementObserver | Touches the trims that a moved Part concerns and keeps the in-memory face memory. Key `trimmed_profile.TrimPlacementObserver`. | `trimmed_profile.py:TrimPlacementObserver`, `ensure_observer` |
| TreeSelection | Selection and document observer that draws the overlay of the Interlock selected on its own. Key `interlock_highlight.TreeSelection`, installed with `selection=True`. | `interlock_highlight.py:TreeSelection`, `ensure_tree_selection` |
| qt_lifetime | `keep_alive_until_destroyed` keeps a Python-owned top-level widget until Qt emits `destroyed`, then invalidates its wrapper. `invalidate_wrapper_on_destroy` invalidates a loader-built widget's wrapper on `destroyed`. `release_layout_item_wrappers` drops the wrappers of layout items. `is_alive` checks a wrapper. | `qt_lifetime.py` |
| RecomputeFrameForgeObjectsCommand | Walks `ActiveDocument.Objects`. For each profile, trim or cutout / drill hole, it first recomputes the matching objects in `OutList`, then calls `obj.recompute()` and prints a count per label. Active while a document is open. Scripts call the same walk as `recompute_frame_objects(doc=...)` ([scripting](../../scripting.md)). | `utilities.py:RecomputeFrameForgeObjectsCommand`, `_utils.py:recompute_frame_objects`, `is_profile`, `is_trimmedbody`, `is_extrudedcutout` |

Who installs the shared observers:

| Observer | Installed by | Code |
|---|---|---|
| TrimPlacementObserver | `TrimmedProfile.__init__`, `onDocumentRestored` | `trimmed_profile.py:ensure_observer` |
| NewPieceObserver | `FoldedBar.__init__`, `onDocumentRestored`, which also mark the document | `folded_bar.py:ensure_observer().wait(obj.Document)` |
| NewestPieceObserver | `ProfilePattern.__init__`, `onDocumentRestored`, which also mark the document | `profile_pattern.py:ensure_observer().wait(obj.Document)` |
| TreeSelection | `ViewProviderInterlock.attach`, `interlock_highlight.panel_opened` | `interlock.py:ViewProviderInterlock.attach`, `interlock_highlight.py:panel_opened` |

**Panel-scoped observers** are not in the registry. Each one is added and removed by the panel or helper that owns it:

| Observer | Added | Removed | Code |
|---|---|---|---|
| A task panel as a selection observer | Right after `Gui.Control.showDialog` | `clean()` | e.g. `create_extend_cut_tool.py:show_panel` / `clean`, `create_end_miter_tool.py:765` / `clean` |
| `_RecomputeEnd` | `FoldedBarTaskPanel._resume_later` | `_stop_watching`, from `_resume` or `clean` | `create_folded_bar_tool.py` |
| `_DepthAfterSketch` (GUI document observer) | Its constructor, which keeps itself in the class-level set `_listening` | `stop()`, on `slotResetEdit` of its sketch or `slotDeletedDocument` | `create_extruded_cutout_tool.py:_DepthAfterSketch` |
| `_SectionEditGuiObserver` (GUI document observer) | Library manager, when a section is opened for sketch editing | `_restore`, or the dialog when it stops watching (`detach` + `removeDocumentObserver`, `library_manager_dialog.py:2717`) | `library_manager_dialog.py:_SectionEditGuiObserver` |

## Data

This feature has no `data.md` because it stores nothing. The gate queue, `_INSTALLED`, `_TEARDOWN`,
`PieceFollower._waiting` and `qt_lifetime._pinned` all live in memory only. They are never written to a document or
to the preferences. The in-memory face memory of `TrimPlacementObserver` belongs to cuts and is described in
[cuts data](../cuts/data.md).

## Depends on / used by

- Uses: FreeCAD document and selection observer APIs (`App.addDocumentObserver`, `Gui.Selection.addObserver`,
  `Gui.addDocumentObserver`), `Gui.Control` for deferred buttons, the `QtCore.QTimer.singleShot` event loop, and
  `shiboken6.isValid` / `invalidate`. See [system context](../../architecture/c4-context.md).
- Used by:
  - [cuts](../cuts/README.md): gated End Miter, Extend / Cut and Notch panels; `TrimPlacementObserver`.
  - [cutouts and holes](../cutouts-and-holes/README.md): gated Drill Hole panel; `_DepthAfterSketch`.
  - [folded bars](../folded-bars/README.md): `NewPieceObserver`; the panel's own guard.
  - [profile pattern](../profile-pattern/README.md): `NewestPieceObserver`; the panel's own guard.
  - [joints](../joints/README.md): `TreeSelection`; the Interlock panel's own guard.
  - [profiles](../profiles/README.md), [parametric line](../parametric-line/README.md),
    [libraries](../libraries/README.md) and [output](../output/README.md): `qt_lifetime` only (`create_profiles_tool.py`,
    `parametric_line_panel.py`, `library_manager_dialog.py`, `populate_ids_tool.py`, `create_bom_tool.py`).
- Errors these components print are listed in the [error catalog](../../operations/errors.md). This feature adds
  "MaxProFrame: observer not removed: …" to the Report view log (`observers.py:_quietly`). Terms are defined in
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

## See also

[States](states.md) · [Flows](flows.md) · [Architecture decisions](../../adr/) · [Docs map](../../README.md)
