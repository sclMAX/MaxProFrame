# Repair projects saved without the workbench

Branch `fix/restore-lost-proxies` (worktree `.freecad-test/wt-repair`), from main 36966c4f. A project opened and saved
while MaxProFrame does not load keeps its shapes and properties, but its pieces are dead. MaxProFrame repairs it.

## Specs

- **S1** The report (forum topic 97874, post 24): "during updates, it wasn't always possible to download files from the
  server. The real problem, though, is that the old files are deleted first, leaving only a backup. When the program is
  restarted, the workbench fails to load; if you save your project while the workbench isn't loaded, all your work
  effectively turns into nothing (becomes useless)." The failed update is of FreeCAD's Addon Manager: out of scope.
- **S2** A MaxProFrame object whose `Proxy` was lost gets the proxy its factory gives it, for every kind in
  `view_restore.VIEW_PROVIDERS` (profile, custom profile, trim, cutout, drill hole, tab / slot / finger piece, Interlock,
  Folded Bar, Unfolded Bar, Folded Corner, Profile Pattern, Parametric Line), also when made by older versions.
- **S3** The kind is told only from what the file keeps (type and properties). An object that does not match exactly one
  kind is left untouched. An object of another addon is never changed.
- **S4** State the proxy keeps outside the properties is worked out from the properties and links (`Profile.bevels_combined`,
  `FingerPiece.role`, others found). When it cannot be, the object is left untouched and named.
- **S5** Repaired, the piece is as one never damaged: same shape, placement, properties, links, label and visibility right
  after the repair, and it follows an edit of its path, body or target as the undamaged document does.
- **S6** In the GUI it has its icon, its children in the tree and its edit panel again, in the session where it is
  repaired or, if FreeCAD cannot attach a view provider to an open document, once saved and opened again; the message
  says so.
- **S7** It runs on the documents already open when the workbench is activated, and on those opened while it is active.
  No observer is added at import or start-up, nor left when another workbench is active (FreeCAD/Addons#220, M2:
  `odd/tasks/addons-220-review.md`, S2).
- **S8** An intact document is not changed, touched, recomputed nor marked modified.
- **S9** The user is told once per document, in their language: how many pieces were repaired, which ones were not, and to
  save the project to keep the repair. The file on disk is not written by the repair.
- **S10** FreeCAD 1.1.4, 26.3 and the weekly.

## Tasks

- T1 | S2-S5, S8 | spike and repair function with its tests, without the GUI | worker | done (commit with this line)
- T2 | S6, S7, S9 | when it runs, view providers, message, translations | inline | done (commit with this line)
- T3 | S1-S10 | docs, CHANGELOG, independent verification with damaged documents of every kind | verifier |

## Log

- L1 (2026-12-31) Proposal to Max: "¿Hago la reparación automática apenas cierre Notch?" Max: "si".
- L2 (2026-12-31) Reproduced on 26.3 (`.freecad-test/perf/lost.py`): opened without the package and saved, `Proxy` is
  `null` in Document.xml; 56 properties of a profile and 32 of a trim stay, and the shapes. Opened again with the
  package, moving the path changes nothing.
- L3 (2026-12-31) T1. Told by TypeId, `MaxProFrameVersion` and properties; only `Profile` keeps state outside them
  (`bevels_combined`, from its bevel properties). Limit of S2: a Parametric Line of 1.0.0 to 1.9.0 is the same as one of
  FrameForge, so it is not repaired. FreeCAD without the package shows and saves every object visible: what the user hid
  is lost, a replaced piece is hidden again.
- L4 (2026-12-31) A view provider set after opening gets its icon but FreeCAD does not call `attach`: no children, and
  the drill hole and pattern panels do not open. Calling `obj.ViewObject.Proxy.attach(obj.ViewObject)` gives both back in
  the same session (1.1.4 and 26.3). `restore_view` paints a repaired profile grey: keep its colour.
- L5 (2026-12-31) T2. `ProjectRepair` is installed by `Activated` and removed by `Deactivated`: a damaged project open in
  another workbench is repaired when MaxProFrame is activated. End to end with real damage (FreeCAD without the addon,
  save, addon back) on 26.3 and 1.1.4: repaired and told once, follows its path, and opens intact once saved.
