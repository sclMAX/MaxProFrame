---
title: Folded bars — overview
owner: sclMAX
sources:
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/folded_bar_ends.py
  - freecad/maxproframe/folded_bent.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/folded_corner.py
  - freecad/maxproframe/folded_geometry.py
  - freecad/maxproframe/unfolded_bent.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/init_gui.py
verified: 5027b899
status: current
---

# Folded bars

A Folded Bar replaces a chain of square or rectangular tube profiles that meet end to end with **one tube that is
laser-notched and bent** at each corner. The bar is one piece for the BOM, the cut list and the IDs, as long as its
developed length. The Unfolded Bar is the same bar as one straight solid from X = 0 along +X, for STEP, IGES or BREP
export to a tube laser (`folded_bar.py` module docstring, `create_folded_bar_tool.py:UnfoldBarCommand`).

Main use cases:

- **Fold a chain.** Command `MaxProFrame_FoldedBar` ("Folded Bar") opens a task panel with the selected pieces. Pieces
  clicked while the panel is open are added at the end of the bar. Ctrl+click, or deselecting, drops one. The first
  piece is where the bar starts (`FoldedBarCommand`, `FoldedBarTaskPanel.addSelection`).
- **Set each corner.** Each corner has its own outer radius, clearance, key, key diameter, K-factor, tangent hinge and
  joint (`Miter` or `Stepped`, with step depth and flip). A closed frame stays open at one corner, which has its own
  joint, step and clearance (`FoldedBarTaskPanel._present_fields`, `OPEN_FIELDS`).
- **Edit a bar.** Double-click or *Edit* opens the same panel on the bar (`ViewProviderFoldedBar.setEdit`). *Remove*
  takes off the end tube of the first or last corner of an open bar, or opens a closed frame at another corner
  (`FoldedBarTaskPanel._removal`).
- **Extend a bar.** While editing, a clicked tube that meets one end of the bar joins it. In the new-bar panel, a
  click on another Folded Bar closes the panel and edits that bar with the listed tubes (`_extend`, `_extend_other`).
- **Unfold.** Command `MaxProFrame_UnfoldBar` ("Unfold Bar"), active with exactly one Folded Bar or bent piece selected,
  makes its Unfolded Bar labelled `<bar>_Unfolded` (`UnfoldBarCommand`, `folded_bar.py:make_unfolded_bar`). A bent piece
  in no Folded Bar is laid out by `unfolded_bent.py`, its cuts on a bend too ([flow](flows.md#unfold-a-bent-piece)), and
  so are those of the bent pieces of a bar.
- **Cut the tubes of a bar.** Drill Hole, Cutout, End Miter, Extend Cut, Notch and Interlock work on a tube of the
  bar through a click on it. The bar then folds the new piece (`folded_bar.segment_at`, `follow_new_pieces`).
- **Do it from a script.** `make_folded_bar`, `make_unfolded_bar` and `make_folded_corner` work without the GUI. How to
  call them is in [scripting](../../scripting.md#folded-bars-and-interlocks), and what they check in
  [flows](flows.md#checks-of-the-make_-functions).

A bar, open or closed, takes [bent pieces](../profiles/README.md#bent-pieces) too, anywhere in it, folded at their
straight ends (`folded_bent.py`). The bends may be in the plane of the folds or in another one. A hole or cutout that
touches a bend is cut whole at the end: where the piece has it and, unfolded, with `unfolded_bent.laid_tools`. Refused: one
with no one place on the straight bar or that reaches a fold, a Stepped open corner in a closed frame with a bent piece, and
too little straight between a fold and a bend. Two pieces that meet at both corners have the same pair of profiles at both:
the order of the two says which corner opens (`build_chain`), the panel puts them in the order that folds the corner
nearest the click (`_fold_clicked_corner`), and `cuts_at_folds` tells the corner a trim cuts by the
vertexes it makes. An End Miter may cut at both (without `MiterEnd`): it is welcome, and the bar leaves out what it takes
off at the fold (`Segment.cut_at_fold`). A bar whose tube is bent later folds it too.

Both commands are in the "MaxProFrame Folded Miters" toolbar and the "Folded Miters" menu
(`init_gui.py:toolbox_folded`). The design notes behind the code are in `odd/tasks/folded-miter.md`,
`folded-corners.md`, `stepped-corners.md`, `tangent-hinge.md`, `extend-folded-bar.md`, `folded-bar-tools.md` and
`pending-followups.md`. The user guide is [docs/tutorial.md](../../tutorial.md#folded-miters), section "Folded miters".
Terms such as *profile*, *path edge*, *anchor*, *End Miter* and *Extend / Cut* are defined in the
[glossary](../../glossary.md); profiles are described in [profiles](../profiles/README.md) and trims in
[cuts](../cuts/README.md).

## How a corner folds

`folded_chain.build_chain` orders the tubes and computes each corner: its bend angle (how far the path turns), its
bend axis (normal to both paths) and its outer wall (the wall that stays whole and bends).
`unfolded_geometry.unfold` lays the segments one after the other on the X axis. Between two segments the outer wall
gets the bend allowance θ·(r + K·t). The other walls get a V notch whose flanks meet when folded, an optional
half-circle key (tab on one flank, socket in the other) and a relief arc next to the bent wall. A `Stepped` joint stops
the V at the inner wall band and cuts that band with tube cross-sections only.
`folded_geometry.fold_bar` bends the unfolded solid back: each bend strip is revolved around the bend axis, and each
segment goes back where its profile was drawn. Both shapes are therefore built from the same cuts
(`folded_geometry.py` and `unfolded_geometry.py` module docstrings).

A bar with bent pieces is split at its bends (`folded_bent.py:_parts`). The straight parts, which hold every corner, go
through `unfold` and `fold_bar` as above. Folded, the rest of each bent piece stays where it is drawn. Unfolded, each
bend is its section along its length on the neutral axis. The parts are then joined (`_joined`); the unfolded bar shows
where each bend starts on the rounded edges of the tube (`_refine_flat`). `DevelopedLength` includes the bends.

## Components (C4 level 3)

The whole workbench runs inside the FreeCAD process: see [C4 context](../../architecture/c4-context.md).

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI (workbench code)"]
        cmd["FoldedBarCommand / UnfoldBarCommand"]
        panel["FoldedBarTaskPanel"]
        vpb["ViewProviderFoldedBar"]
        tools["Drill Hole, Cutout, End Miter, Extend Cut, Interlock tools"]
    end
    subgraph app["FreeCAD App (document objects and geometry)"]
        bar["FoldedBar proxy"]
        corner["FoldedCorner proxy"]
        unf["UnfoldedBar proxy"]
        obs["NewPieceObserver"]
        ends["folded_bar_ends"]
        chain["folded_chain.build_chain"]
        ug["unfolded_geometry.unfold"]
        fg["folded_geometry.fold_bar"]
    end
    prefs["FreeCAD parameters Mod/MaxProFrame"]
    cmd --> panel
    vpb -->|"setEdit"| panel
    panel -->|"chain and settings checks"| chain
    panel -->|"check_settings"| ug
    panel -->|"make_folded_bar, update_corners"| bar
    panel -->|"last values, auto preview"| prefs
    bar --> corner
    bar --> chain
    bar --> ug
    bar --> fg
    unf -->|"unfolded_bar"| bar
    obs -->|"follow_new_pieces"| bar
    tools -->|"segment_at, release_piece"| bar
    tools --> ends
```

| Component | Responsibility | Code |
|---|---|---|
| FoldedBarCommand | Registers `MaxProFrame_FoldedBar`; active with an open document; opens the panel with the selection and adds it as selection observer | `create_folded_bar_tool.py:FoldedBarCommand` |
| UnfoldBarCommand | Registers `MaxProFrame_UnfoldBar`; makes the Unfolded Bar in transaction "Unfold Bar", undone when it is refused | `create_folded_bar_tool.py:UnfoldBarCommand` |
| FoldedBarTaskPanel | Corner list, Corner fields, live preview, Remove, extend, transaction "Create Folded Bar" or "Edit Folded Bar", waits while a recompute runs (S15) | `create_folded_bar_tool.py:FoldedBarTaskPanel` |
| FoldedBar | Document object proxy: builds the chain from its tubes, unfolds and folds it, hides the segment tips, copies the profile data the BOM reads, warns past the stock length | `folded_bar.py:FoldedBar` |
| FoldedCorner | Shapeless `App::FeaturePython` holding the settings of one corner; the bar links it, so editing it recomputes the bar | `folded_corner.py:FoldedCorner` |
| UnfoldedBar | Document object proxy: the straight solid of its bar or bent piece at the document root | `folded_bar.py:UnfoldedBar` |
| ViewProviderFoldedBar | Tree children (segments, corners, interlocks), double-click edit, shows the tips again on delete | `folded_bar.py:ViewProviderFoldedBar` |
| NewPieceObserver | `PieceFollower` that relinks every bar to the newest piece of each of its tubes, and the Unfolded Bar of a bent piece to its newest one, at the next recompute, with or without the GUI | `folded_bar.py:NewPieceObserver`, `ensure_observer` |
| build_chain | Validates the selection (family, size, material, meeting ends, foldable corners) and returns segments and corners; raises `ChainError` | `folded_chain.py:build_chain` |
| unfold / check_settings | Checks every corner (radius, K-factor, step, fingers, key, tube lengths) and builds the straight solid; raises `UnfoldError` | `unfolded_geometry.py:unfold`, `check_settings` |
| folded_bent | Bent pieces in a bar: `BentSegment` with its straight end runs, `check_bent`, `unfold_bent`, `fold_bent` | `folded_bent.py` |
| unfold_piece / laid_tools / lay_out | The straight bar of a bent piece in no Folded Bar; `laid_tools` gives the solids of a cut on the straight bar, there and in a Folded Bar, and `lay_out` places each one, rigidly | `unfolded_bent.py` |
| fold_bar | Bends the unfolded solid back into the frame | `folded_geometry.py:fold_bar` |
| segment_at / release_piece / follow_new_pieces | Let the cut tools act on the tube under a click and keep the bar linked to the right piece | `folded_bar.py` |
| free_end_tubes / is_whole_bar | A whole bar picked in End Miter or Extend Cut stands for the tubes at its free ends | `folded_bar_ends.py` |

## Depends on / used by

- **Uses**
  - [Profiles](../profiles/README.md): only `Square Hollow` and `Rectangular Hollow` profiles fold
    (`folded_chain.py:FOLDABLE_FAMILIES`). The chain reads `ProfileWidth`, `ProfileHeight`, `Thickness`, `Material`,
    `Family` and the path edge (`Target`). The geometry reads `RadiusLarge`, `RadiusSmall` and `MakeFillet`
    (`unfolded_geometry.py:hinge_height`, `_corner_radius`). The bar copies `Family`, `CatalogFamily`, `SizeName`,
    `Material`, `LinearWeight` and `UnitPrice` (`FoldedBar._copy_profile`).
  - [Cuts](../cuts/README.md) and [cutouts and holes](../cutouts-and-holes/README.md): the trims, cutouts and drill
    holes on a tube move with its segment (`unfolded_geometry.py:_segment_changes`). `piece_stack` and
    `profile_pattern.newest_piece` find a tube's pieces.
  - [Joints](../joints/README.md): a `Fingers` Interlock on a folded corner splits the stepped band into fingers
    (`folded_bar.py:corner_interlocks`, `interlock.py:on_folded_corner`, `interlock_settings`). Interlocks are listed
    in the bar's `Interlocks` (`interlock.py:make_interlock` appends to it).
  - [Recompute and observers](../recompute-and-observers/README.md): `NewPieceObserver` is an `observers.PieceFollower`
    installed with `observers.ensure`. The panel does not use `recompute_gate.RecomputeGate`. It has its own wait queue
    (`FoldedBarTaskPanel._busy`, `_wait`, `_RecomputeEnd`).
  - Errors of the preview: `error_messages.py:failures` (imported as `_failures` through `create_end_miter_tool.py`).
    Opening a document saved without the GUI: `view_restore.py:restore_view`.
  - Helpers shared with End Miter: `create_end_miter_tool.py:_built_on`, `_ctrl_held`, `GAP_DELAY_MS`,
    `remove_overlay`, `scene_graph`. Expression binding: `expression_fields.py:bind`, `restore_expressions`.
  - Preferences: `Folded Bar Auto Preview`, the `Folded Corner …` last values and `Stock Length`. They are listed in
    [config](../../operations/config.md).
- **Used by**
  - [Output](../output/README.md): `create_bom.py` counts a Folded Bar as one piece (`DevelopedLength`, `PID`) and
    skips its segments and its Unfolded Bar (`_utils.py:folded_into_bar`, `is_unfoldedbar`). `populate_ids.py`
    groups identical bars by family, material, size, where each face of the solid is and the developed length, so the
    mirror image of a bar is another piece (`BarShape`), in the BOM and the cut list too, which show the factory bends.
    A bar in error is not compared: it is a group of its own (`bent_shape`, `PieceInError`).
  - [Cuts](../cuts/README.md) and [cutouts and holes](../cutouts-and-holes/README.md):
    `create_drill_hole_tool.py`, `create_extruded_cutout_tool.py`, `create_end_miter_tool.py` and
    `create_extend_cut_tool.py` call `segment_at` and `release_piece`. The Extend Cut panel, and the Notch panel made
    from it, refuse a cut at a folded corner (`create_extend_cut_tool.py:fold_problem`), and so does the End Miter one
    (`create_end_miter_tool.py:_fold_problem`).
  - [Joints](../joints/README.md): `create_interlock_tool.py` uses `segment_at`, `bar_chain` and `folding_bar`.

Errors surface as panel messages (OK disabled) or as a bar in error after its recompute; the catalog is in
[errors](../../operations/errors.md). Failure paths are drawn in [flows](flows.md).

## Open questions

- Should the bar refuse, on recompute, a cut a script makes at a folded corner?
  Today only the Folded Bar, End Miter, Extend Cut and Notch panels check it (see [states findings](states.md#findings)).
  TBD (owner: sclMAX)
- Should `make_folded_bar` refuse a tube that another bar already folds, as the panel does? See
  [flows](flows.md#checks-of-the-make_-functions). TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Glossary](../../glossary.md) · [Docs map](../../README.md)
