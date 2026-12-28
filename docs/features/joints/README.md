---
title: Joints — Interlock (fingers, tabs, highlight)
owner: sclMAX
sources:
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/interlock_geometry.py
  - freecad/maxproframe/interlock_highlight.py
  - freecad/maxproframe/create_interlock_tool.py
  - freecad/maxproframe/tab_interlock.py
  - freecad/maxproframe/tab_geometry.py
  - freecad/maxproframe/miter_finger_geometry.py
  - freecad/maxproframe/miter_finger_interlock.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/_utils.py
verified: 8c47f7fd
status: current
---

# Joints

An **Interlock** adds laser-cut shapes between the two faces of a joint, so one tube locates on the other before
welding. One command, `MaxProFrame_Interlock` (`create_interlock_tool.py:InterlockCommand`), makes every kind. It sits
in the `MaxProFrame` toolbar next to the cuts (`init_gui.py`, `toolbox_maxproframe`). The user clicks two faces, and
the panel works out which Interlock they make (`InterlockTaskPanel._deduce`). It tries the kinds in this order:

1. **Fingers at a folded corner**: the inner walls of the two tubes at one folded corner of a
   [Folded Bar](../folded-bars/README.md). The fingers are cut in the bar's unfold (`interlock.py:make_interlock`,
   `folded_bar.py:corner_interlocks`, `unfolded_geometry.py:_bends`).
2. **Fingers at an End Miter corner**: the inner walls of two separate tubes, each cut by its own
   [End Miter](../cuts/README.md) against the other. Each tube gets a finger piece (`_Fg`)
   (`miter_finger_interlock.py:make_miter_fingers`, `miter_finger_geometry.py`).
3. **Tabs at a T joint**: a wall of a crossbar and the face of the rail it butts against. The crossbar gets a tabs
   piece (`_Tb`) and the rail a slots piece (`_Sl`) (`tab_interlock.py:make_tab_interlock`, `tab_geometry.py`).

The miter corner is tried before Tabs. If either tube has an End Miter against the other, the pair is never taken for
a T joint (`_deduce`: `miter.found`). A pair that makes no Interlock creates nothing. The panel says why and keeps OK
disabled. Double-clicking an Interlock, or one of its pieces, opens the same panel to edit it
(`interlock.py:EDIT_PANEL`, `ViewProviderInterlockPiece.doubleClicked`).

The tubes must be straight. A [bent piece](../profiles/README.md#bent-pieces), or a Link to one, is refused with "{} is
a bent piece: this tool does not follow its bends yet." (`profile_chain.py:bent_problem`). The panel checks it first
(`_deduce`), Tabs and miter fingers check it again when they are made and at every recompute
(`tab_interlock.py:refuse_bent_tubes`), and a Folded Bar folds no bent piece
([folded bars](../folded-bars/flows.md#failure-catalogue)).

The **interlock highlight** draws the two faces of an Interlock and its corner over the 3D view. It shows in the
panel and whenever exactly one Interlock is selected (`interlock_highlight.py`).

The user guide is [docs/tutorial.md](../../tutorial.md#interlock), section "Interlock". The three factories also run
without the GUI: how to call them is in [scripting](../../scripting.md#folded-bars-and-interlocks), and what they check in
[flows](flows.md#checks-of-the-make_-functions). Terms are defined in the
[glossary](../../glossary.md).

## Components (C4 level 3)

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI process: MaxProFrame workbench"]
        cmd["InterlockCommand"]
        panel["InterlockTaskPanel"]
        vp["ViewProviderInterlock"]
        vpp["ViewProviderInterlockPiece (Tab, Slot, Finger)"]
        hl["interlock_highlight: InterlockOverlay, TreeSelection"]
    end
    subgraph model["Document model"]
        obj["Interlock proxy"]
        geo["interlock_geometry: KINDS, FingerSettings, TabSettings"]
        tabs["tab_interlock: TabPiece, SlotPiece, give_back"]
        tgeo["tab_geometry: TJoint, make_tabs"]
        mf["miter_finger_interlock: FingerPiece"]
        mgeo["miter_finger_geometry: MiterCorner, make_fingers"]
        bar["folded_bar: corner_interlocks, bar_settings"]
        unf["unfolded_geometry: fingers in the unfold"]
    end
    cmd --> panel
    vp -->|"setEdit"| panel
    vpp -->|"doubleClicked"| vp
    panel -->|"make_interlock"| obj
    panel -->|"tab_order, make_tab_interlock"| tabs
    panel -->|"miter_order, make_miter_fingers"| mf
    panel --> hl
    vp -->|"attach: ensure_tree_selection"| hl
    obj --> geo
    tabs --> tgeo
    mf --> mgeo
    mf -->|"reuses pieces and faces"| tabs
    bar -->|"interlock_settings"| obj
    bar --> unf
    tgeo --> occ["FreeCAD Part / OCC (external)"]
    mgeo --> occ
```

| Component | Responsibility | Code |
|---|---|---|
| `InterlockCommand` | Collects the preselected faces and their picked points, then opens the panel as a selection observer. | `freecad/maxproframe/create_interlock_tool.py:InterlockCommand.Activated` |
| `InterlockTaskPanel` | Takes two faces, works out the kind, makes the Interlock in an open transaction, applies field changes and recomputes, shows refusals, and handles OK, Cancel and Apply and continue. With `edited`, it edits an Interlock without picking. | `create_interlock_tool.py:InterlockTaskPanel` |
| `clicked_face` / `picked_face` / `picked_corner` | Read a click as a face of a Folded Bar tube (`folded_bar.segment_at`) and test whether it is an inner wall of a folded corner. | `create_interlock_tool.py` |
| `Interlock` | Proxy of an `App::FeaturePython` with no shape. Holds the links and the settings, hides the properties of the other kind, and removes its pieces when deleted. | `freecad/maxproframe/interlock.py:Interlock` |
| `make_interlock` | Creates Fingers at a folded corner and appends them to the bar's `Interlocks`. Refuses a bar that is no Folded Bar, and unknown property names or values (`_check_values`). | `interlock.py:make_interlock` |
| `ViewProviderInterlock` | Icon, double-click and edit through `EDIT_PANEL`. Installs the tree-selection highlight on `attach`. | `interlock.py:ViewProviderInterlock` |
| `interlock_geometry` | The kind registry `KINDS`, the settings classes with their own checks, and `InterlockError`. | `freecad/maxproframe/interlock_geometry.py` |
| `tab_interlock` | Finds the crossbar and rail faces (`tab_order`, `_located`), checks the joint (`_check`, `_check_bar_end`), refuses bent tubes (`refuse_bent_tubes`), creates `TabPiece` and `SlotPiece`, remembers and finds faces again (`face_snapshot`, `found_face`), and hands back the piece under a removed piece (`give_back`). | `freecad/maxproframe/tab_interlock.py` |
| `tab_geometry` | `TJoint`, the tab and slot solids, and the checks that need the joint (end on the rail, tip size, slots on the flat part). | `freecad/maxproframe/tab_geometry.py:make_tabs`, `_Layout.check` |
| `miter_finger_interlock` | Finds the two End Miters (`_miters`, `_check_gaps`), checks the bar ends (`_check_bar_ends`), creates the two `FingerPiece`s, and gives the S6 refusal for unmitered corners (`unmitered_corner`). | `freecad/maxproframe/miter_finger_interlock.py` |
| `miter_finger_geometry` | `MiterCorner`, the finger and cut solids of each tube, and the depth and fit checks. | `freecad/maxproframe/miter_finger_geometry.py:make_fingers`, `_Layout.check` |
| `corner_interlocks` / `bar_settings` | Match each folded-corner Interlock to a corner of the bar and hand its `FingerSettings` to the unfold. | `freecad/maxproframe/folded_bar.py` |
| `interlock_highlight` | `drawing` (faces and mark), `InterlockOverlay` (Coin annotation) and `TreeSelection` (selection and document observer). | `freecad/maxproframe/interlock_highlight.py` |

> Inferred: the miter-corner code reuses the Tabs plumbing (`_InterlockPiece`, `_make_piece`, `found_face`,
> `give_back`) because both kinds put cutout-like pieces on top of a tube's stack. The folded-corner kind has no
> pieces because the bar cuts it in the unfold.

## Depends on / used by

- Uses: [profiles](../profiles/README.md) (`folded_chain.base_profile`, `Family`, `Thickness`, `ProfileWidth`,
  `ProfileHeight`, `profile.section_shift`; `profile_chain.bent_problem`, `refuse_bent`); [cuts](../cuts/README.md) (miter fingers read the End Miter trims in each
  stack, `TrimmedProfile.miter_planes` and `MiterGap`; tabs read the Extend Cut against the rail,
  `TrimmedProfile.extend_cut_plane` and `TrimGap`, in `tab_interlock.py:_end_plane`);
  [cutouts and holes](../cutouts-and-holes/README.md) (the pieces subclass `extruded_cutout.ExtrudedCutout`;
  `drill_hole._on_plane`, `_element`); [folded bars](../folded-bars/README.md) (`segment_at`, `folding_bar`,
  `bar_chain`, `follow_new_pieces`, `release_piece`, `Interlocks`);
  [recompute and observers](../recompute-and-observers/README.md) (`observers.ensure` for `TreeSelection`);
  `ff_tools.place_in_container_of`; `view_restore.restore_view` (an Interlock saved without the GUI gets its view
  provider, and so do its pieces: `Interlock.onDocumentRestored`).
- Used by: [output](../output/README.md). The BOM, Cut List and Piece Table take the length of a tabs or finger piece
  to its tips (`_utils.py:sets_its_length`, `length_along_normal`) and the cut ends of the piece under it
  (`cut_ends.py`).
- Configuration: the last settings kept per kind, `Interlock Kind` and `LAST_VALUE_PARAMS` (see
  [config](../../operations/config.md#interlock-create_interlock_toolpy)). The field limits `MAX_COUNT` and `MAX_SIZE`
  are in [NFR](../../architecture/nfr.md).
- Errors: `InterlockError`, the bar's `UnfoldError`, and `ValueError` for wrong arguments of the factories (see
  [errors](../../operations/errors.md)).

## Findings

- [Scripting](../../scripting.md#folded-bars-and-interlocks) says `make_interlock` "adds fingers or tabs at a corner of
  a Folded Bar". With `Kind="Tabs"` it makes no tabs: see [flows](flows.md#checks-of-the-make_-functions).
- More findings on `Kind` are in [states](states.md#findings) and on the pieces in [data](data.md#findings).

## Open questions

- Should `Kind` be read-only on every Interlock, as it is on a miter-corner one? See [states](states.md#findings).
  TBD (owner: sclMAX)
- Deleting one piece of a two-piece Interlock (`_Tb`, `_Sl` or one `_Fg`) keeps the Interlock and the other piece
  (`Interlock.unsetupObject` runs only when the Interlock itself is deleted). Is that intended? TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Cuts](../cuts/README.md) ·
[Folded bars](../folded-bars/README.md) · [Errors](../../operations/errors.md) ·
[C4 context](../../architecture/c4-context.md) · [Docs map](../../README.md)
