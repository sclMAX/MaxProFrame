---
title: Recompute and observers — states
owner: sclMAX
sources:
  - freecad/maxproframe/recompute_gate.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/proxy_restore.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/qt_lifetime.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/create_interlock_tool.py
verified: a65d5221
status: current
---

# Recompute and observers — states

None of these states is saved, except the `Visibility` that [view restore](#view-of-an-object-opened-in-the-gui)
reads and sets: they live in Python memory and end with the panel, the observer or the process
(see [README](README.md#data)).

## Recompute gate (one per gated panel)

`RecomputeGate` keeps a hold depth (`_depth`), a work queue (`_waiting`), one deferred button (`_button`) and a
`_releasing` flag. The state names below are names for combinations of those fields; the code has no enum.

```mermaid
stateDiagram-v2
    [*] --> Free
    Free --> Held: hold()
    Held --> Held: nested hold() or its end
    Held --> Queued: wait(work) or defer(button)
    Queued --> Queued: more wait / defer
    Queued --> Held: clear()
    Held --> Free: outermost hold ends, nothing queued
    Queued --> Releasing: outermost hold ends normally
    Queued --> Stranded: exception inside the outermost hold
    Releasing --> Releasing: run next work, skip it if panel inactive
    Releasing --> Free: queue and button empty
    Stranded --> Held: next hold()
    Stranded --> Free: clear()
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| Free | Held | The panel starts its own recompute | — | `RecomputeGate.hold` (`_depth += 1`); e.g. `ExtendCutTaskPanel._update_preview`, `_restore_edit`, `accept` (edit) |
| Held | Held | Code inside the hold holds again, or that inner hold ends | `_depth` stays above 0 | `RecomputeGate.hold` |
| Held | Queued | A timer, click, key or list action arrives during the recompute | `held` | `RecomputeGate.wait` (equal work is queued only once) |
| Held | Queued | OK, Cancel or Apply pressed during the recompute | `held` | `RecomputeGate.defer` (the last button pressed wins). FreeCAD gets `False`, so the dialog stays open |
| Queued | Held | The panel closes during the recompute | — | `RecomputeGate.clear`, from `clean()` in every gated panel |
| Held | Free | The outermost hold ends | queue empty, no button | `RecomputeGate.hold` → `_release` (nothing to run) |
| Queued | Releasing | The outermost hold ends without an exception | `_depth == 0`, not already `_releasing` | `RecomputeGate.hold` → `_release` |
| Releasing | Releasing | Each queued work, then the button | `_active()`; work for a closed panel is skipped | `RecomputeGate._release`, `_press` (closes the dialog when the button returns True) |
| Releasing | Releasing | A queued work holds the gate again and queues more | its own hold ends while `_releasing` | `_release` returns at once; the outer loop runs what it queued, then the button |
| Releasing | Free | Queue and button are empty | — | `_release`. The first error a work raised is raised now; the remaining work and the button have already run |
| Queued | Stranded | An exception leaves the outermost hold | — | `hold`'s `finally` lowers `_depth`, but `_release` is not reached. Pinned by `tests/test_recompute_gate_order.py:test_an_error_inside_the_hold_leaves_the_queue_for_the_next_release` |
| Stranded | Held | The next `hold()` | — | Its end runs the stranded queue |

The panels whose guard is not a `RecomputeGate` are described in their feature docs:
[folded bars](../folded-bars/flows.md) (`_busy`, `_wait`, `_RecomputeEnd`, `_run_waiting`) and
[profile pattern](../profile-pattern/README.md) (`_recomputing`, `_pending`, `_defer`). The Interlock panel
(`create_interlock_tool.py`) returns False from `accept`, `reject` and `apply_and_continue` while `_recomputing`.

## Shared observer lifetime (per key)

There is one state machine per key in `observers._INSTALLED` (for example `folded_bar.NewPieceObserver`).

```mermaid
stateDiagram-v2
    [*] --> NotInstalled
    NotInstalled --> Installed: ensure(name, factory)
    Installed --> Installed: ensure, same factory (no-op)
    Installed --> Installed: ensure, other factory (replaced)
    Installed --> RemovalScheduled: last document closes, GUI
    RemovalScheduled --> Installed: a document is open when the timer runs
    RemovalScheduled --> NotInstalled: no document open
    Installed --> NotInstalled: last document closes, no GUI
    Installed --> NotInstalled: remove_all()
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| NotInstalled | Installed | First object of the type made, opened or shown (see [README](README.md#components-c4-level-3)) | no entry under `name` | `observers.ensure`: `App.addDocumentObserver`, plus `Gui.Selection.addObserver` with `selection=True`; then `_teardown_last` |
| Installed | Installed | `ensure` again | `entry.factory is factory` | `observers.ensure` returns the existing observer |
| Installed | Installed (new object) | The module that owns the factory was run again (`importlib.reload`) | another factory under the same name | `observers.ensure` → `_remove(name)`, then install |
| Installed | RemovalScheduled | The last open document is deleted, with the GUI | every name in `App.listDocuments()` is that document | `Teardown.slotDeletedDocument` → `QTimer.singleShot(0, _remove_all_without_documents)` |
| RemovalScheduled | Installed | The timer runs | `App.listDocuments()` is not empty | `_remove_all_without_documents` does nothing. Pinned by `tests/test_observer_lifetime.py:test_the_observers_stay_when_a_document_opens_before_the_teardown_runs` |
| RemovalScheduled | NotInstalled | The timer runs | no document is open | `_remove_all_without_documents` → `remove_all` |
| Installed | NotInstalled | The last open document is deleted, without the GUI | same as above | `Teardown.slotDeletedDocument` → `_remove_installed` |
| Installed | NotInstalled | Tests or explicit cleanup | — | `observers.remove_all` |
| (any) | (same) | Workbench activated or deactivated | — | The shared observers stay. `init_gui.py:MaxProFrame.Activated` / `Deactivated` only install and remove `proxy_restore.py:project_repair`, which is not in `_INSTALLED` |

### Teardown observer

```mermaid
stateDiagram-v2
    [*] --> Absent
    Absent --> Attached: first ensure()
    Attached --> Attached: every ensure() re-adds it last
    Attached --> Spent: last document closes, no GUI
    Spent --> Attached: next ensure() replaces it
    Attached --> Absent: remove_all()
    Spent --> Absent: remove_all()
```

`_teardown_last` removes the current `Teardown` and adds a new one after every `ensure`. FreeCAD calls observers in
the order they were added, so every other observer sees the last document close before it is removed
(`observers.py:_teardown_last`). Without the GUI, `Teardown` cannot remove itself while FreeCAD is running its method,
so it stays "Spent" (`observers.py:Teardown` docstring;
`tests/test_observer_lifetime.py:test_without_the_gui_the_teardown_leaves_itself_to_the_next_install`).

## PieceFollower document mark (per follower, per document)

The mark is the document's name in `PieceFollower._waiting`. Which triggers apply to each subclass, and how its
`follow` relinks, is in [folded bars states](../folded-bars/states.md) and
[profile pattern states](../profile-pattern/states.md).

```mermaid
stateDiagram-v2
    [*] --> Unmarked
    Unmarked --> Marked: wait(doc)
    Marked --> Following: recompute starts [concerns(doc)]
    Marked --> Unmarked: recompute starts [not concerns(doc)]
    Following --> Unmarked: follow(doc) returns
    Following --> Marked: follow(doc) raises
    Marked --> [*]: document deleted
    Unmarked --> [*]: document deleted
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| Unmarked | Marked | A Folded Bar or pattern made or opened; the Unfolded Bar of a bent piece opened | — | `FoldedBar.__init__`, `onDocumentRestored`; `UnfoldedBar.onDocumentRestored`; `ProfilePattern.__init__`, `onDocumentRestored` (`ensure_observer().wait`) |
| Unmarked | Marked | A `PIECE_LINKS` property (`TrimmedBody`, `baseObject`) changes; an object is deleted | document not `Restoring` | `PieceFollower.slotChangedObject`, `slotDeletedObject`, `_wait_unless_restoring` |
| Unmarked | Marked | An object is restored into the document (open, paste, duplicate) | document `Restoring` | `PieceFollower.slotCreatedObject` |
| Unmarked | Marked | `Visibility` of a piece made on another changes; an `OWN_LINKS` property of a follower is set | not `Recomputing`, not `Restoring`, not inside `follow` (`_following`) | `PieceFollower.slotChangedObject` |
| Unmarked | Marked | Undo or Redo | — | `PieceFollower.slotUndoDocument`, `slotRedoDocument` |
| Marked | Following | The document starts a recompute: `slotBeforeRecomputeDocument` with the GUI and on FreeCAD 26.3; on FreeCAD 1.1.4 under `freecadcmd`, where that slot never fires, the first `slotRecomputedObject` of a document recompute (document `Recomputing`) | `concerns(doc)`; once per recompute (`_followed`) | `PieceFollower.slotBeforeRecomputeDocument`, `slotRecomputedObject`, `_follow_if_waiting` (removes the mark first) |
| Marked | Unmarked | The document starts a recompute, as above | not `concerns(doc)` | `slotBeforeRecomputeDocument`, `slotRecomputedObject`, `_follow_if_waiting` |
| Following | Marked | `follow(doc)` raises | — | Marked again and re-raised, so FreeCAD reports it in the Report view and the next recompute retries |
| any | (gone) | The document is deleted | — | `PieceFollower.slotDeletedDocument` |

**Follow at the first object (FreeCAD 1.1.4 headless).** `_followed` records, per document, how the recompute
running now had its chance to follow: before it started, at its first object, or followed at its first object. A
recompute of one object (`obj.recompute()`, document not `Recomputing`) follows nothing and keeps the mark for the
next document recompute. When the follow ran at the first object, followers that recompute had already computed
against the piece they linked before stay touched; at `slotRecomputedDocument` each of them is recomputed once,
followed by every object using it, in dependency order (`_recompute_touched_followers`, guarded by `_COMPUTING_AGAIN` so that it starts no other follow). The objects using a follower that fails again are not computed and stay touched. The record heals
itself: a recompute that raised before `slotRecomputedDocument` leaves it behind, and the next thing done in the
document outside a recompute (`wait`, or a `slotRecomputedObject` while the document is not `Recomputing`) removes
it (`_over_unless_recomputing`), so a stale record does not turn the follow off; the `PieceFollower` docstring gives
the exact retry. With the GUI and on FreeCAD 26.3 the record is set by `slotBeforeRecomputeDocument` and the
first-object path does nothing.

## View of an object opened in the GUI

A factory gives an object its MaxProFrame view provider only when the GUI is up, so a document saved by `freecadcmd`
has none. Each proxy calls `restore_view` from `onDocumentRestored`. It has to be then: FreeCAD never attaches a view
provider set once the document is open (`view_restore.py` module docstring). The
[project repair](flows.md#a-project-saved-without-the-workbench-is-repaired) works on an open document, so it calls
`attach` itself (`proxy_restore.py:_restore_views`).

```mermaid
stateDiagram-v2
    [*] --> HasProvider: saved by the GUI
    [*] --> NoProvider: saved without the GUI
    NoProvider --> Shown: restored [saved shown, not replaced]
    NoProvider --> Hidden: restored [saved hidden or replaced]
    NoProvider --> NoProvider: error before the provider is set
    HasProvider --> [*]: left as saved
    Shown --> [*]
    Hidden --> [*]
```

| Case | Result | Code |
|---|---|---|
| The view has a proxy that is not an `int` | Nothing changes, whatever its color or visibility | `view_restore.py:_restore` |
| No proxy, or the `int` FreeCAD leaves on a Folded Corner restored before its bar | The view provider of `VIEW_PROVIDERS`, which brings the icon, the tree children and the edit panel. A Custom Profile gets its own (`ViewProviderCustomProfile`) | `_restore`, `_view_provider` |
| The file saves the object hidden | Hidden | `saved_visibility` |
| A trim, cutout, drill hole or interlock piece is made from the object, or a Folded Bar folds it | Hidden, whatever the file saves | `replaced` |
| Neither | Shown | `_restore` |
| A profile | Also gets the color of the Create Profile panel, `profile.py:PROFILE_COLOR`. The other kinds keep the color FreeCAD gives them | `_restore` |
| The Parts and groups holding the object | Shown, unless the file saves them hidden | `_show_groups` |
| A MaxProFrame object merged or imported into a document (`Importing`) | Keeps the `Visibility` its own file saves | `saved_visibility` |
| The file does not exist, or saves no `Visibility` for the object | Taken as saved shown | `saved_visibility` |
| `Document.xml` cannot be read | Taken as saved shown, with one warning per file: "MaxProFrame: the saved visibility of <path> was not read, …" | `_saved` |
| Any error with one object | Report view error "MaxProFrame: the view of <Label> was not restored: <error>"; the other objects are restored and the document opens | `restore_view` |

`saved_visibility` reads the file, not `obj.Visibility`: FreeCAD 1.1.4 hides every object as it opens a document, and a
file saved without the GUI has no view data to show it again. `Document.xml` is read once per opened file
(`_saved`, a cache of one entry keyed by path, date and size).

The factories save the right `Visibility` without the GUI too: `_utils.py:hide` hides a piece that another one replaces,
or the sketch of a cutout, in the view, or in the saved `Visibility` when there is no view.

| Object | Who calls `restore_view` |
|---|---|
| Profile | `profile.py:Profile.onDocumentRestored` |
| Trim | `trimmed_profile.py:TrimmedProfile.onDocumentRestored` |
| Cutout, drill hole | `extruded_cutout.py:ExtrudedCutout.onDocumentRestored`, `drill_hole.py:DrillHole.onDocumentRestored` |
| Folded Bar and its Folded Corners, Unfolded Bar | `folded_bar.py:FoldedBar.onDocumentRestored`, `UnfoldedBar.onDocumentRestored` |
| Interlock and its tab, slot and finger pieces | `interlock.py:Interlock.onDocumentRestored` |
| Profile Pattern | `profile_pattern.py:ProfilePattern.onDocumentRestored` |
| Parametric line | `parametric_line.py:ParametricLine.onDocumentRestored` |
| Every object the project repair gives its proxy back | `proxy_restore.py:_restore_views`, for those no `onDocumentRestored` above gave a view provider: a corner without its bar, a trim without its body |

Pinned by `tests/test_headless_gui_restore.py`.

## Qt wrapper of a Python-owned top-level widget

```mermaid
stateDiagram-v2
    [*] --> Pinned: keep_alive_until_destroyed(widget)
    Pinned --> Released: Qt emits destroyed
    Released --> [*]
```

| From | To | Trigger | Code |
|---|---|---|---|
| — | Pinned | A panel or dialog form is created | `qt_lifetime.keep_alive_until_destroyed` stores it in `_pinned[id(widget)]`; e.g. `ExtendCutTaskPanel.__init__`, `populate_ids_tool.py:PopulateIDsTaskPanel.__init__` |
| Pinned | Released | `deleteLater`, `WA_DeleteOnClose`, or the parent is deleted | `release` pops the entry and calls `shiboken6.invalidate` (skipped when shiboken6 is missing) |

`invalidate_wrapper_on_destroy` does the same for a widget built by the UI loader, without pinning it.
`release_layout_item_wrappers` invalidates layout items while their C++ objects still exist; it is called from
`create_profiles_tool.py:_release_layout_item_wrappers`.

## Findings

1. **The shared observers ignore the workbench hooks.** `init_gui.py:MaxProFrame.Activated` and `Deactivated` only install
   and remove the observer of the project repair. The shared observers live from first use until the last document closes.
   This matches the documented design (`observers.py` module docstring) and is not a leak.
2. **The gate covers only the panel's own recompute.** `RecomputeGate.held` is true only inside the panel's
   `hold()`. The End Miter, Extend / Cut, Notch and Drill Hole panels do not wait while the user, the expression
   editor or another document recomputes. The Folded Bar panel does (`create_folded_bar_tool.py:_busy`: "a
   recompute the panel did not start … pumps Qt events all the same (issue #148)"), and so does the Interlock panel
   (`create_interlock_tool.py:_busy`).
   > Inferred: a gated panel's preview timer that fires during a recompute the panel did not start could run a
   > boolean inside it, which is the freeze `odd/tasks/panel-recompute-deadlock.md` S1 describes. Not reproduced.
3. **Stranded queue after an exception.** If the outermost `hold()` raises, the queue and the deferred button
   stay until the next `hold()` ends. Meanwhile `held` is false, so new `wait` / `defer` calls run their work at
   once, ahead of the older queued work. A deferred OK or Cancel stays unrun until the next hold, which may never
   come, so the user has to press it again. Tests pin this as intended (see the table above).
   > Inferred: rare in practice. The preview recomputes catch their exceptions
   > (`ExtendCutTaskPanel._rebuild_preview`, `EndMiterTaskPanel.accept_edit`).
4. **Buttons dropped by the Interlock panel.** OK, Cancel and Apply and continue pressed while `_recomputing` return
   False and are not remembered (`create_interlock_tool.py:accept`, `reject`, `apply_and_continue`). The gated
   panels defer the same presses. See [README open question 3](README.md#open-questions).
5. **Observer forgotten if its removal fails.** `observers._remove` pops the entry from `_INSTALLED` before calling
   `App.removeDocumentObserver`. If that call raises, the error is only logged (`_quietly`), and the observer
   may stay attached with no record left to remove it later. `ensure` handles the same risk on install: it removes
   the document observer when `Gui.Selection.addObserver` fails.
   > Inferred: it is not known when FreeCAD's remove call raises.
6. **Spent Teardown without the GUI.** After the last document closes headless, one `Teardown` observer stays
   attached with nothing to remove. This is by design and pinned by a test (see above).
7. **Work for a closed panel is dropped on purpose.** `_release` skips work and the button when `_active()` is
   false, and `clear()` empties the queue (`RecomputeGate` docstring: "queued work is dropped once it closed").
8. **Only some panels scroll to their messages.** Extend / Cut, Notch, Drill Hole and the Cutout / Hole depth panel bring
   a new message into sight (`error_messages.py:bring_into_sight`). End Miter, Folded Bar, Interlock and Profile Pattern
   only set the text of their label, so in a panel taller than the task view it can appear out of sight
   (`create_profile_pattern_tool.py:_show_messages`, `create_interlock_tool.py`, `create_folded_bar_tool.py`).
9. **Objects that are not MaxProFrame's are not restored.** `VIEW_PROVIDERS` lists MaxProFrame proxies only. On FreeCAD
   1.1.4 the other objects of a document saved without the GUI stay as FreeCAD opens them, hidden
   (`tests/test_headless_gui_restore.py:test_parts_without_maxproframe_pieces_open_as_freecad_opens_them` pins it for
   Parts).
   > Inferred: the copies of a Profile Pattern are plain `App::Link` objects without a proxy, so they would open hidden
   > there too, with their pattern shown: `ProfilePattern._show_copies_as` does nothing while the document is restored.
   > The tests compare the pattern but not its copies. Not reproduced.
