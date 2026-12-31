---
title: Folded bars — data model
owner: sclMAX
sources:
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/folded_bent.py
  - freecad/maxproframe/unfolded_bent.py
  - freecad/maxproframe/folded_corner.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/_utils.py
verified: 5027b899
status: current
---

# Folded bars — data model

Three document object types are saved in the `.FCStd` document: the Folded Bar (`Part::FeaturePython`), its Folded
Corners (`App::FeaturePython`, no shape) and the optional Unfolded Bar (`Part::FeaturePython`). Their proxies keep no
state of their own: `dumps` returns None (`FoldedBar.dumps`, `FoldedCorner.dumps`, `UnfoldedBar.dumps`). The chain,
the corner settings and the unfolded result are rebuilt on each recompute from the linked pieces and properties.

Objects are recognised by duck typing, not by class: `_utils.py:is_foldedbar` (`Part::FeaturePython` with `Segments`
and `DevelopedLength`), `is_unfoldedbar` (`Part::FeaturePython` with `FoldedBar`) and
`folded_corner.py:is_folded_corner` (`App::FeaturePython` with `PieceA` and `OuterRadius`).

```mermaid
erDiagram
    CONTAINER ||--o{ FOLDED_BAR : "holds (place_in_container_of first piece)"
    CONTAINER ||--o{ FOLDED_CORNER : "holds (container of its bar)"
    FOLDED_BAR }o--|{ PIECE : "Segments (tips, chain order)"
    FOLDED_BAR }o--|{ PROFILE : "BaseTubes (tube of each segment)"
    FOLDED_BAR ||--|{ FOLDED_CORNER : "Corners (chain order, open corner last)"
    FOLDED_BAR ||--o{ INTERLOCK : "Interlocks"
    FOLDED_CORNER }o--|| PROFILE : "PieceA"
    FOLDED_CORNER }o--|| PROFILE : "PieceB"
    INTERLOCK }o--|| PROFILE : "PieceA, PieceB"
    PIECE }o--|| PROFILE : "piece_stack (trims, cutouts, holes)"
    PROFILE }o--|| PATH_EDGE : "Target (a line, an arc or a tangent chain)"
    UNFOLDED_BAR }o--o| FOLDED_BAR : "FoldedBar (global link)"
    UNFOLDED_BAR }o--o| PROFILE : "FoldedBar, of a bent piece"
    UNFOLDED_BAR }o--o| PIECE : "BentPiece (hidden), of a bent piece"
    FOLDED_BAR {
        linklist Segments
        linklist BaseTubes
        linklist Corners
        linklist Interlocks
        length DevelopedLength
        string PID
    }
    FOLDED_CORNER {
        link PieceA
        link PieceB
        bool Open
        length OuterRadius
        enum Joint
    }
```

- A tube folds into one bar only. The panel refuses a piece another bar folds (`folding_bar`,
  `FoldedBarTaskPanel.add_member`, `_extend`). The data model itself does not forbid two bars linking one tube, and
  `make_folded_bar` does not check it.
- A Folded Corner is identified by the **names** of its two profiles, in either order (`folded_corner.corner_key`).
  Trims, cutouts and holes made later on a tube therefore keep the corner. The same key matches an Interlock
  (`interlock.py:interlock_key`).
- `PIECE` is any object of a tube's piece stack: the profile itself, or a trim, cutout or drill hole built on it
  (`_utils.py:piece_stack`, `folded_chain.base_profile`). A segment's *tip* is the newest piece of its tube
  (`profile_pattern.newest_piece`).
- The Folded Bar joins the folder or Part of its first piece, and each corner joins the container of its bar
  (`make_folded_bar`, `make_folded_corner`, `ff_tools.place_in_container_of`). The Unfolded Bar is not placed in a
  container: it stays at the document root, hence the global link (`UnfoldedBar.add_properties` comment).

## Data dictionary

Lengths are `App::PropertyLength` values; the code's docstrings state them in mm (`CornerSettings`,
`folded_bar.py:stock_length`). *t* is the tube wall thickness (`Thickness` of the first segment's profile), *depth*
the tube size across the bent wall (`folded_chain.Corner.depth`), *θ* the bend angle.

### FoldedBar (`folded_bar.py:FoldedBar.add_properties`)

| Field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| MaxProFrameVersion | String | Version that created the object | — | — | `add_properties` (`version.__version__`) |
| PID | String, read-only | Piece ID shown in the BOM | — | — | `populate_ids.py` ([output](../output/README.md)) |
| Segments | LinkList, read-only | Pieces folded, in chain order from the start | ≥ 2 pieces of foldable tubes, straight or bent (`build_chain`) | — | `set_segments` (from `make_folded_bar`, the panel preview, `follow_new_pieces`, `FoldedBar._follow_tips`); `release_piece`; `_restore_edited` |
| BaseTubes | LinkList, hidden | Tube (bottom of the piece stack) of each segment, same order. Lets a segment fall back to its tube when its piece is removed (`bar_tips`) | Same order as `Segments` | — | `set_segments`; `onDocumentRestored` fills it for old bars; `_restore_edited` |
| Corners | LinkList | Folded Corner objects in chain order, then the open corner of a closed frame | One per folded corner, plus one `Open` when closed | — | `update_corners` (makes, reorders, removes); `_restore_edited` |
| Interlocks | LinkList | Interlock objects on the corners | Each on a folded corner; at most one per corner (`corner_interlocks`) | — | `interlock.py:make_interlock` (appends) |
| DevelopedLength | Length, read-only | Length of the unfolded bar: the length to cut. Its bent pieces count on their neutral axis, with what their `BendKFactor` adds | > 0 | mm | `FoldedBar.execute` (`unfold(...).length`) |
| Family, CatalogFamily, SizeName, Material | String, read-only | Copied from the first segment's profile for the BOM | `CatalogFamily` falls back to `Family` | — | `FoldedBar._copy_profile` |
| ApproxWeight | Float, read-only | `LinearWeight × DevelopedLength / 1000` | ≥ 0 | kg ("Approximate weight in Kilogram") | `_copy_profile` |
| Price | Float, read-only | `UnitPrice × DevelopedLength / 1000` | ≥ 0 | currency TBD (owner: sclMAX), as for [profiles](../profiles/data.md) | `_copy_profile` |
| Shape | Part shape | Folded solid with real bend radii, in the bar's own frame | One sound solid (`_sound`) | — | `FoldedBar.execute` |

The bar hides each segment tip on recompute, also without the GUI (`execute`: `segment.tip.Visibility = False`). When a
document saved without the GUI opens in it, the bar, its corners and the Unfolded Bar get their view providers, and the
pieces a bar folds stay hidden (`FoldedBar.onDocumentRestored`, `UnfoldedBar.onDocumentRestored`,
`view_restore.py:restore_view`, `replaced`). The delete handler shows
them again (`ViewProviderFoldedBar.onDelete`).

### FoldedCorner (`folded_corner.py:FoldedCorner.add_properties`)

Name `FoldedCorner`, label `Corner_<A>_<B>` (`make_folded_corner`). Each numeric property maps to one
`unfolded_geometry.CornerSettings` field (`folded_corner.py:SETTINGS_PROPERTIES`). The corner properties are written
by `set_corner_settings`, called from `make_folded_corner` and `update_corners`, and by the property editor or an
expression. The panel's Corner fields bind to `OuterRadius`, `Clearance`, `KeyDiameter`, `KFactor` and `StepDepth`
when one corner is selected (`create_folded_bar_tool.py:EXPRESSION_PROPERTIES`, `_bind_fields`).

| Field | Type | Meaning | Valid values (checked by `unfold`) | Units | Default |
|---|---|---|---|---|---|
| MaxProFrameVersion | String, read-only | Version that created it | — | — | current version |
| PieceA, PieceB | Link | Profiles of the two tubes meeting at the corner | Both set; else the corner is ignored (`corner_key` is None) | — | set by `make_folded_corner` |
| Open | Bool | The corner where a closed frame stays open: the bar starts and ends here | Exactly one on a closed bar (`update_corners`); `open_corner` takes the first | — | False |
| OuterRadius | Length | Radius outside the bend; inside radius r = OuterRadius − t | From hinge height + t (2t without tangent hinge) up to (depth − t)/(1 − cos(θ/2)) − t, rounded down to 0.1 (`_Bend.check_radius`) | mm | property 0; panel `FIRST_VALUES` 10.0 |
| KFactor | Float | Where the neutral axis sits in the wall | 0 = automatic (DIN 6935: 0.325 + 0.25·log10(r/t), 0.5 from r/t ≥ 5, `automatic_k_factor`); else 0 < K ≤ 1 (`check_k_factor`) | — | 0.0 |
| TangentHinge | Bool | Start the notch where the tube's rounded section edges end | Effective only when the profile has `MakeFillet` (`hinge_height`) | — | False |
| Clearance | Length | Gap between the notch flanks and around the key, half on each side; all of it on the relief arcs | Limited by the key and step checks | mm | property 0; panel 0.5 |
| Key | Bool | Interlocking half-circle key in the notch | — | — | True |
| KeyDiameter | Length | Key diameter | 0 = depth × 0.25 (`KEY_DIAMETER_RATIO`); must fit the notch (`check_key`) | mm | 0 |
| Joint | Enumeration | How the inner wall is cut | `Miter`, `Stepped` (`unfolded_geometry.JOINTS`); `make_folded_corner` refuses another one | — | `Miter` |
| StepDepth | Length | Depth of the step of a Stepped joint | 0 = max(t, `RadiusLarge`) (`automatic_step_depth`); else t ≤ value ≤ min(depth − relief top, depth/2), rounded down to 0.1 (`_check_step_depth`) | mm | 0 |
| StepFlip | Bool | The segment after covers the step instead of the one before | Ignored by a Miter joint and with fingers (`_bends`: `step_flip=stepped and fingers is None and …`) | — | False |

On the open corner, `unfold` reads only `Joint`, `Clearance`, `StepDepth` and `StepFlip` (`_open_step`;
`create_folded_bar_tool.py:OPEN_FIELDS`).

A corner opened from a document saved before a property existed gets that property with its default
(`FoldedCorner.onDocumentRestored`).

The panel's spin boxes accept at most 1000 mm (`create_folded_bar_tool.py:MAX_SIZE`). The defaults and the
remembered last values are listed in [config](../../operations/config.md) (`LAST_VALUE_PARAMS`, `FIRST_VALUES`).

### UnfoldedBar (`folded_bar.py:UnfoldedBar.add_properties`)

| Field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| MaxProFrameVersion | String | Version that created it | — | — | `add_properties` |
| FoldedBar | LinkGlobal | The bar, or the bent profile, this is the straight solid of | A Folded Bar, a bent Profile, or None (then `execute` does nothing) | — | `make_unfolded_bar`; `onDocumentRestored` turns an old local link into a global one |
| BentPiece | LinkGlobal, hidden; only on the bar of a bent piece | Newest trim, cutout or drill hole of that profile, so the bar recomputes after it | — | — | `folded_bar.py:follow_piece` |
| Label | — | `<bar label>_Unfolded`, or of the bent profile | Renamed with its Folded Bar only while it still has that form (`FoldedBar.onChanged`); not with a bent profile | — | `make_unfolded_bar`, `FoldedBar.onChanged` |
| Shape | Part shape | Straight solid from X = 0 along +X, with every cut | One sound solid | mm | `UnfoldedBar.execute` (`_at_its_place`) |

## Runtime structures (not saved)

| Structure | Holds | Code |
|---|---|---|
| `Chain` | `segments`, `corners`, `closed`, `open_point` | `folded_chain.py:Chain` |
| `Segment` | profile, tip, start, end, direction, length, section axes, width, height, thickness; `to_bend` (a straight end run of a bent piece); `frame` (its chain, when its two pieces meet at both corners) and `cut_at_fold` (what the trims against the other piece take off at the fold of that frame) | `folded_chain.py:Segment` |
| `BentSegment` | the segment of a bent piece: also its path, its `legs` (bends and straight runs, in chain order) and its straight end runs `first` and `last` | `folded_bent.py:BentSegment` |
| `Corner` | indexes `before` / `after`, point, `bend_angle` (degrees), axis, `outer_normal`, `depth` | `folded_chain.py:Corner` |
| `CornerSettings` | the corner settings above plus `interlock` (finger or tab settings) | `unfolded_geometry.py:CornerSettings` |
| `UnfoldedBar` (dataclass) | shape, length, `UnfoldedCorner` list, segment placements; with bent pieces, those of each straight part in `folds` | `unfolded_geometry.py:UnfoldedBar` |
| `UnfoldedCorner` | bend angle, inside radius, bend allowance, start X, frame, step split, finger split, hinge height | `unfolded_geometry.py:UnfoldedCorner` |
| Unfold cache | the last `unfold` result, reused by the Unfolded Bar unless the bar is touched | `FoldedBar.execute` (`self.unfolded`), `unfolded_bar` |

> Inferred: the dataclass `unfolded_geometry.UnfoldedBar` and the proxy `folded_bar.UnfoldedBar` share a name but
> are different things (geometry result vs document object). Code that imports both would need an alias.

## Tolerances (code constants)

| Constant | Value | Use | Code |
|---|---|---|---|
| `MEET_TOLERANCE` | 1e-4 mm | Path ends this close meet | `profile_chain.py` (`meeting_points`) |
| `CONTINUITY_TOLERANCE` | 1e-4 mm | Section shift across a fold still counts as continuous | `folded_chain.py` |
| `PICK_TOLERANCE` | 1e-2 mm | A clicked point this close lies on a tube face | `folded_bar.py` |
| `FIX_TOLERANCE` | 1e-3 mm | Largest tolerance the solid fix may use | `unfolded_geometry.py:sound_solid` |
| `RADIUS_STEP`, `STEP_DEPTH_STEP` | 0.1 mm | Rounding of the largest radius and step depth in messages | `unfolded_geometry.py` |
| `STRAIGHT_STEP` | 0.1 mm | The straight a bent piece needs at a fold is rounded up to it in the message | `unfolded_geometry.py:_check_runs` |
| `SAME_VOLUME` | 1e-5, relative | Volume of the joined parts of a bar with bent pieces against the sum of theirs | `folded_bent.py:_joined` |
| `SAME_CUT` | 1e-7, relative to the piece | What a cut takes off against what its tools take off | `unfolded_bent.py:laid_tools` |

## Retention

Folded Bars and their corners live and die with the FreeCAD document; there is no other storage. When the bar is
removed (not by undo), its corners and Interlocks that no other bar links are removed with it (`unsetupObject`,
`remove_corners`, `remove_interlocks`). The Unfolded Bar is not removed with it (see
[states findings](states.md#findings)).
