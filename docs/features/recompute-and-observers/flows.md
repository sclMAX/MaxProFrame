---
title: Recompute and observers — flows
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
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
verified: a65d5221
status: current
---

# Recompute and observers — flows

States and their code are in [states](states.md); components are in the [README](README.md).

## Panel change triggers a preview recompute through the gate

The example is the Extend / Cut panel. End Miter, Notch and Drill Hole follow the same pattern
(`create_end_miter_tool.py:_update_preview`, `create_drill_hole_tool.py` `_update_preview`).

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant P as ExtendCutTaskPanel
    participant G as RecomputeGate
    participant D as Document
    participant Q as Qt event loop
    U->>P: types a Gap (preview timer started)
    Q->>P: timer fires: _update_preview()
    P->>G: wait(_update_preview)
    G-->>P: False (gate free)
    P->>G: hold() (depth 1)
    P->>D: recompute()
    D->>Q: progress bar pumps events
    Q->>P: timer fires again: _update_preview()
    P->>G: wait(_update_preview)
    G-->>P: True (queued once)
    U->>P: presses OK: accept()
    P->>G: defer(accept)
    G-->>P: True, FreeCAD gets False
    D-->>P: recompute returns
    P->>G: hold ends (depth 0): _release()
    G->>P: _update_preview() with the latest values
    G->>P: accept() via _press
    P-->>G: True
    G->>Q: Gui.Control.closeDialog()
```

- **Re-entrancy.** If a queued work holds the gate again (step 16 recomputes), whatever it queues runs in the same
  release loop, before the button. Its own hold returns at once because `_releasing` is set
  (`RecomputeGate._release` docstring; `tests/test_recompute_gate_order.py`).
- **Clicks during the recompute.** A click is queued as `partial(self.addSelection, doc, obj, sub, other)`
  (`ExtendCutTaskPanel.addSelection`). Each click is a new `partial` object, so each one is queued in its own turn.
  The same bound method (`_update_preview`) is queued only once (`RecomputeGate.wait`).
- **OK while editing** runs its recompute inside `hold()` too (`ExtendCutTaskPanel.accept`,
  `EndMiterTaskPanel.accept`).

### Failure paths

```mermaid
sequenceDiagram
    autonumber
    participant P as Panel
    participant G as RecomputeGate
    participant F as FreeCAD
    alt a queued work raises
        G->>P: work 1 raises (error kept)
        G->>P: work 2 and the button still run
        G-->>P: first error raised after the loop
    else panel closed during the recompute
        F->>P: closed() (document closed, other dialog)
        P->>G: clean(): clear()
        G->>G: release: nothing left, or work skipped as _active() is False
    else exception inside the outermost hold
        P-->>G: hold exits by exception (depth 0)
        Note over G: queue and button kept, run at the end of the next hold()
    end
```

- In the panels, a trim that fails to recompute does not raise; its status says so. The panel reads it back
  (`create_extend_cut_tool.py:_rebuild_preview`, `error_messages.py:failures`) and discards the preview. The messages the user sees
  are in the [error catalog](../../operations/errors.md).
- The stranded-queue case is [states finding 3](states.md#findings).

## A Folded Bar follows a new piece

`NewestPieceObserver` (patterns) runs the same `PieceFollower` flow. The relinking itself is described in
[folded bars](../folded-bars/flows.md) and [profile pattern](../profile-pattern/flows.md).

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant B as FoldedBar proxy
    participant R as observers.ensure
    participant O as NewPieceObserver
    participant C as Cut command
    participant D as Document
    U->>B: creates or opens a Folded Bar
    B->>R: ensure_observer()
    R->>D: App.addDocumentObserver(O), then Teardown last
    R-->>B: O
    B->>O: wait(doc)
    U->>C: makes a trim on a tube of the bar
    C->>D: sets TrimmedBody
    D->>O: slotChangedObject(TrimmedBody)
    O->>O: wait(doc) (not Restoring)
    C->>D: recompute()
    alt GUI, or FreeCAD 26.3
        D->>O: slotBeforeRecomputeDocument(doc)
    else FreeCAD 1.1.4 under freecadcmd
        D->>O: slotRecomputedObject(first object computed)
    end
    alt document holds a Folded Bar, or the Unfolded Bar of a bent piece
        O->>D: follow_new_pieces(doc)
        alt follow raises
            O->>O: wait(doc) again
            O-->>D: exception shown in the Report view
        end
    else none of them left
        O->>O: mark dropped, nothing done
    end
    D-->>C: recompute continues with the relinked bar
    opt followed at the first object
        D->>O: slotRecomputedDocument(doc)
        O->>D: recompute once each bar the recompute left touched
    end
```

A command that makes a piece and recomputes within its own Undo step gets the relink in that same step, so one Undo
takes back both (`observers.py:PieceFollower` docstring). While `follow` runs, `_following` is set, so the links it
writes do not mark the document again. On FreeCAD 1.1.4 under `freecadcmd`, where `slotBeforeRecomputeDocument`
never fires, the follow runs at the first object the recompute computes; a bar computed before the relink is
recomputed once when the recompute ends, then the objects using it ([states](states.md#piecefollower-document-mark-per-follower-per-document)). The GUI and FreeCAD 26.3 keep the
before-recompute path.

## A document built without the GUI opens in the GUI

```mermaid
sequenceDiagram
    autonumber
    participant F as FreeCAD
    participant P as Proxy
    participant R as view_restore
    participant A as Document.xml
    participant V as ViewObject
    F->>F: restores the objects, and the views saved (none here)
    F->>P: onDocumentRestored(obj)
    P->>R: restore_view(obj, and the parts it answers for)
    R->>V: read Proxy
    alt it has its view provider
        R-->>P: left as saved
    else none
        R->>A: saved_visibility (read once per file)
        R->>R: replaced(obj)
        R->>V: view provider of VIEW_PROVIDERS
        R->>V: show the Parts and groups holding it
        R->>V: Visibility, and the color of a profile
        R->>V: claimChildren() hides what it nests
    end
    opt an error with this object
        R-->>F: Report view error, next object
    end
```

The cases and their results are in [states](states.md#view-of-an-object-opened-in-the-gui). `claimChildren` is called at
once because it hides children, such as the sketch of a cutout: hidden after the document is open, they would touch the
Part holding them (`view_restore.py:_restore`).

## A project saved without the workbench is repaired

Opened and saved while MaxProFrame does not load (a failed update of the addon), a project keeps the shapes, properties
and links of its pieces, but every `Proxy` is null and nothing recomputes them. The workbench repairs it while it is
active: `init_gui.py` installs a `proxy_restore.py:ProjectRepair` in `Activated` and removes it in `Deactivated`, so
MaxProFrame leaves no observer when it is not used.

1. It looks at the documents open when the workbench is activated, and at each one created or activated later, from the
   event loop. While the document is still opening, or a transaction or a task panel is open, it waits (`_busy`) and looks
   again every 500 ms (`RETRY`): Cancel and Undo would take the repair back. When one does (FreeCAD 26.3 hides a command open in a document that is not the
   active one), it repairs again.
2. `restore_proxies` tells the kind of each object without a proxy by its type and properties (`KINDS`), and gives it
   that proxy without running its constructor. What does not match one kind only is left as it is.
3. `onDocumentRestored` runs, as on opening an intact document.
4. The view provider is attached, which FreeCAD does not do in an open document, and the colors of the file stay.
5. Every piece repaired is left to be recomputed: its path or target may have changed while nothing followed it.
6. A message says how many pieces were repaired and names those that were not. The file is written only when the user
   saves it.

Not repaired: the Parametric Lines of versions 1.0.0 to 1.9.0, saved as FrameForge saves its own. FreeCAD without the
addon shows every object: the pieces the user had hidden may stay shown.

## A panel shows a message

```mermaid
sequenceDiagram
    autonumber
    participant P as Panel
    participant E as error_messages
    participant S as _Scroller
    participant A as Scroll area
    participant V as Report view
    alt an action stopped, panel open
        P->>E: tell(text, label)
        E->>V: PrintMessage
        E->>E: bring_into_sight(label)
    else an action stopped, no panel left
        P->>E: tell(text)
        E->>V: PrintError, which FreeCAD notifies
    else a new error or warning of the preview
        P->>E: bring_into_sight(label, editing=True)
    end
    opt the label is in a scroll area
        E->>S: follow(editing)
        loop until the user scrolls or the text is hidden
            A->>S: range changed: the panel is still laid out
            S->>A: ensureWidgetVisible(label), then the field being typed
        end
    end
```

A label outside a scroll area makes its dialog taller instead (`error_messages.py:bring_into_sight`). There is one
`_Scroller` per label, its child, reused for each text.

## Last document closes, or the workbench changes

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant F as FreeCAD
    participant T as Teardown
    participant Q as Qt event loop
    participant R as observers
    Note over U,R: Workbench switch: Activated / Deactivated install / remove only ProjectRepair, no shared observer
    U->>F: closes the last open document
    F->>R: each installed observer: slotDeletedDocument (per-document state dropped)
    F->>T: slotDeletedDocument(doc), called last
    alt GUI
        T->>Q: QTimer.singleShot(0, _remove_all_without_documents)
        Q->>R: _remove_all_without_documents()
        alt a document was opened meanwhile
            R-->>Q: nothing removed
        else no document
            R->>F: remove_all(): removeDocumentObserver, Selection.removeObserver
        end
    else no GUI
        T->>R: _remove_installed() (Teardown itself stays)
    end
```

- Closing a document that is not the last one removes nothing. Each observer only drops what it kept for that
  document: `PieceFollower.slotDeletedDocument`, `NewestPieceObserver.slotDeletedDocument`,
  `TrimPlacementObserver.slotDeletedDocument`.
- A removal that fails is logged as "MaxProFrame: observer not removed: …" and the rest still run
  (`observers.py:_quietly`). See [states finding 5](states.md#findings).

## Task panel closes: panel-scoped observers and Qt wrappers

```mermaid
sequenceDiagram
    autonumber
    participant F as FreeCAD task view
    participant P as Gated panel
    participant G as RecomputeGate
    participant S as Gui.Selection
    participant L as qt_lifetime
    F->>P: accept() / reject() / closed()
    P->>P: clean(): _closed = True, timers stopped
    P->>G: clear()
    P->>S: removeObserver(panel) (errors ignored)
    F->>F: deletes the form with the dialog
    F->>P: form.destroyed: _form_gone (closed() if not yet closed)
    F->>L: form.destroyed: release()
    L->>L: _pinned.pop, shiboken6.invalidate(wrapper)
```

The form is created as `keep_alive_until_destroyed(load_form(...))`, and `destroyed` is connected to `_form_gone`
because FreeCAD may close the dialog without OK, Cancel or `closed()` (`ExtendCutTaskPanel.__init__`). Once
invalidated, the wrapper cannot resolve to a new `QObject` that Qt later allocates at the same address
(`qt_lifetime.py:invalidate_wrapper_on_destroy`, `keep_alive_until_destroyed`).

`_form_gone` runs while FreeCAD deletes the dialog, and a recompute there runs events: FreeCAD 1.1.4 then may show a
panel it is deleting and crash. The panels take back what they did at once, and recompute in the next turn of the event
loop (`recompute_gate.py:recompute_discarded`, `form_gone`): End Miter, Extend / Cut, Notch, Interlock, Folded Bar,
Profile Pattern and Drill Hole.

## Recompute MaxProFrame objects command

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as RecomputeFrameForgeObjectsCommand
    participant D as ActiveDocument
    participant V as Report view
    U->>C: menu, toolbar or M, R
    C->>C: recompute_frame_objects()
    loop every object in ActiveDocument.Objects
        alt profile, trim or cutout / drill hole, not recomputed yet
            C->>C: recurse into obj.OutList first
            C->>V: "<Label> ..."
            C->>D: obj.recompute()
            C->>V: "ok"
        end
    end
    C->>V: "<Label> = <count>" per label
```

Code: `utilities.py:RecomputeFrameForgeObjectsCommand.Activated`, which calls `_utils.py:recompute_frame_objects` and
counts the labels of the list it returns. The type tests are in `_utils.py`: `is_profile`
(`ProfileWidth`, `ProfileHeight`, `ProfileLength`), `is_trimmedbody` (`TrimmedBody`) and `is_extrudedcutout`
(`baseObject`). The command is active while a document is open (`IsActive`).

Findings:

- Each object is recomputed once, also when several pieces are made from it. The final count per label adds the objects
  that share a label.
- "ok" is printed whatever `obj.recompute()` returns. Nothing is caught, so an exception stops the walk.
- No transaction, no gate, and no `doc.recompute()` (the call is commented out).
  The recompute of one object follows no piece: the `PieceFollower` relinks wait for the next recompute of the document
  (`observers.py:PieceFollower` docstring). Folded Bars, patterns, interlocks and parametric lines are not recomputed
  by this command. See [README open question 2](README.md#open-questions).
