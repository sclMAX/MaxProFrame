---
title: Folded bars — states
owner: sclMAX
sources:
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/folded_bar_ends.py
  - freecad/maxproframe/folded_bent.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/folded_corner.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/profile_chain.py
verified: c87fbb4f
status: current
---

# Folded bars — states

No object has a `Status` property. Their lifecycles come from FreeCAD's recompute status (valid or in error), the
`Open` and `Joint` properties of the corners, the shape of the chain (open or closed), and which piece each segment
links. The fields are described in [data](data.md#data-dictionary).

## Folded Bar: recompute status

```mermaid
stateDiagram-v2
    state "Folded (valid)" as Folded
    state "In error" as Error
    state "Document marked" as Marked
    [*] --> Error: make_folded_bar, chain or settings refused
    [*] --> Folded: make_folded_bar, recompute succeeds
    Folded --> Marked: piece made, link changed, undo or redo, piece shown or hidden
    Marked --> Folded: follow_new_pieces, then execute succeeds
    Marked --> Error: follow_new_pieces, then execute raises
    Folded --> Error: corner, tube or interlock changed, execute raises
    Error --> Folded: cause fixed, execute succeeds
    Folded --> [*]: removed
    Error --> [*]: removed
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Folded / In error | Panel preview or OK | The panel only calls it when `_check` finds no problem. A script may call it with any pieces: a `ChainError` then leaves the bar without corners, in error (see [flows](flows.md#checks-of-the-make_-functions)) | `folded_bar.py:make_folded_bar` |
| Folded | Document marked | A `PIECE_LINKS` change, an `OWN_LINKS` (`Segments`, `BaseTubes`) set by hand, removal, restore, undo or redo, a visibility change | The document holds a Folded Bar (`concerns`) | `observers.py:PieceFollower`, `folded_bar.py:NewPieceObserver` |
| Document marked | Folded / In error | Next recompute of the document | With the GUI, and on FreeCAD 26.3, `follow` runs before it. On FreeCAD 1.1.4 without the GUI it runs once the recompute has computed its first object: see [following without the GUI](#following-without-the-gui). If it fails the document stays marked | `PieceFollower.slotBeforeRecomputeDocument`, `slotRecomputedObject`, `follow_new_pieces` |
| Folded | In error | `execute` raises `ChainError` (`bar_chain`) or `UnfoldError` (`bar_settings`, `unfold`, "does not fold into one solid", `_sound`) | — | `FoldedBar.execute` |
| any | removed | Delete | `unsetupObject` (not on undo) removes corners and Interlocks no other bar links; `onDelete` shows the tips | `FoldedBar.unsetupObject`, `ViewProviderFoldedBar.onDelete` |

`execute` also writes `Segments` and `BaseTubes` when the tips changed, and recomputes a touched tip first
(`FoldedBar._follow_tips`). When the developed length exceeds `Stock Length` it only warns: the bar stays valid
(`warn_if_longer_than_stock`).

### Following without the GUI

The result is the same as with the GUI: one recompute folds the new trim, cutout or hole, hides it and leaves nothing
touched. A script does not need to call `follow_new_pieces` itself. On FreeCAD 1.1.4 under `freecadcmd` the way there
differs (`observers.py:PieceFollower` docstring; the marks are in
[recompute and observers](../recompute-and-observers/states.md#piecefollower-document-mark-per-follower-per-document)):

- The bar is relinked after the first object of the recompute, usually the new piece, and recomputes later in that same
  recompute.
- A bar that recompute had already computed, or failed to compute, against the older piece is computed once more when it
  ends, and then its Unfolded Bar (`PieceFollower._recompute_touched_followers`). If the bar fails again, its Unfolded
  Bar stays touched.
- The recompute of one object (`obj.recompute()`), or one that computes nothing, relinks nothing. The mark stays for the
  next recompute.

## Folded Corner: role and joint

```mermaid
stateDiagram-v2
    state "Folded corner" as Folded
    state "Open corner" as Open
    [*] --> Folded: make_folded_corner(open_corner=False)
    [*] --> Open: make_folded_corner(open_corner=True)
    Folded --> Open: update_corners, frame opened here
    Open --> Folded: update_corners, opened elsewhere
    Folded --> [*]: update_corners, corner left the chain
    Open --> [*]: update_corners, chain no longer closed
```

Both roles also carry `Joint` (`Miter` or `Stepped`, default `Miter`). It changes freely in either direction; the
table below lists where.

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| Folded | Open | Remove on a closed frame with one non-open corner selected; preview or OK | Chain closed | `FoldedBarTaskPanel._removal` → `("open", row)`, `remove_corners`, `update_corners` (`obj.Open = is_open`; in a frame of two pieces the two swap in `Segments` and each corner object keeps its `Open`) |
| Open | Folded | Same, when another corner becomes the open one | — | `update_corners` |
| any | removed | The corner's profile pair is no longer in the chain | Kept when its key still matches (it keeps its name and expressions) | `update_corners` (`removeObject` for the leftovers) |
| Miter | Stepped | Joint combo, property editor or expression | Value in `JOINTS`; `_bends` raises `ValueError` otherwise | `FoldedBarTaskPanel._joint_changed`, `set_corner_settings` |

The open corner's joint sets the **end mode** of a closed bar (`unfolded_geometry.unfold`, `_open_step`):

| Open corner `Joint` | Bar ends | Code |
|---|---|---|
| none (open chain) or `Miter` | Each end is its tube's own tip, with its End Miter if any | `_open_step` returns None |
| `Stepped` | Both ends get the stepped joint instead of their End Miter against each other; other cuts stay. Refused with a bent piece in the frame (`folded_bent._refuse_stepped`) | `_OpenStep`, `_segment_changes(zones=…)` |

## Chain: open bar and closed frame

`Chain.closed` is derived from geometry: no profile has a free path end (`build_chain`). It is never stored.

```mermaid
stateDiagram-v2
    state "No chain" as NoChain
    state "Open bar" as OpenBar
    state "Closed frame" as Closed
    [*] --> NoChain: fewer than 2 pieces or ChainError
    NoChain --> OpenBar: tube added, build_chain succeeds
    OpenBar --> OpenBar: tube added at an end, or end tube removed
    OpenBar --> Closed: last tube meets the first
    OpenBar --> NoChain: piece dropped below 2 (new bar only)
    Closed --> Closed: Remove opens it at another corner
    Closed --> OpenBar: piece dropped (new bar panel only)
```

| Transition | Trigger | Guard | Code |
|---|---|---|---|
| add a tube (new bar) | Click while the panel is open | Base profile exists; not already listed; no other bar folds it | `FoldedBarTaskPanel.addSelection`, `add_member` |
| add a tube (edited bar) | Click while editing | Not another Folded Bar; chain not closed ("… is a closed frame: it takes no more tubes."); no other bar folds it; `build_chain` succeeds with it last or first | `_extend` |
| remove end tubes | Remove with the first or last corner selected | Open chain; an edited bar keeps at least 2 tubes | `_removal` → `("tubes", …)` |
| open elsewhere | Remove with one corner of a closed frame selected | Exactly one non-open row | `_removal` → `("open", row)` |
| drop a piece | Ctrl+click or deselect | New bar only (`removeSelection` returns while editing) | `addSelection`, `removeSelection` |

Free ends seen by other tools: an open bar stands for its first and last tubes. A closed frame stands for none and
says "{bar} is closed: click its tubes to add them." (`folded_bar_ends.free_end_tubes`).

## Segment: which piece it folds

```mermaid
stateDiagram-v2
    state "Folds its tube" as Tube
    state "Folds a newer piece" as Newer
    state "Dropped" as Dropped
    [*] --> Tube: make_folded_bar or panel
    Tube --> Newer: trim, cutout or hole made on the tube
    Newer --> Newer: another piece made on it
    Newer --> Tube: piece removed (release_piece, or BaseTubes fallback)
    Tube --> Dropped: tube removed
    Newer --> Dropped: tube removed
```

| Transition | Trigger | Code |
|---|---|---|
| Tube or newer → newer | Next recompute after a piece is made, with or without the GUI: the bar links `newest_piece` of each tube | `follow_new_pieces`, `bar_tips`, `FoldedBar._follow_tips` |
| Newer → piece below | A tool removing a preview piece first gives it back | `release_piece` (End Miter, Extend Cut, Cutout, Drill Hole tools) |
| Newer → tube | Piece removed without release; FreeCAD drops the link, `BaseTubes` still holds the order | `bar_tubes` |
| any → dropped | Tube removed: it leaves both `Segments` and `BaseTubes` | `bar_tubes` |

## Findings

1. **Some cuts at a folded corner are not refused after the bar exists.** The Folded Bar panel refuses a trim of a
   segment against the other segment of a folded corner (`_check`, `folded_chain.cuts_at_folds`). So does the Extend Cut
   panel (`create_extend_cut_tool.py:fold_problem`), and the Notch panel, which is made from it
   (`create_notch_tool.py:NotchTaskPanel`). `FoldedBar.execute` does not call `cuts_at_folds`,
   `create_end_miter_tool.py` checks neither, and the factories (`make_end_miter_profile`, `make_target_joint` and those
   built on it) do not either. An End Miter made later at a folded corner, or any trim a script makes there, is
   therefore folded without a message.
   > Inferred: the fold then cuts away what the bend keeps (the `cuts_at_folds` docstring: "would cut what the fold
   > keeps").
2. **The Unfolded Bar outlives its bar.** `FoldedBar.unsetupObject` removes corners and Interlocks only. With
   `FoldedBar` None, `UnfoldedBar.execute` returns without touching its `Shape`.
   > Inferred: FreeCAD clears the link when the bar is deleted, so the Unfolded Bar keeps its last straight solid and
   > reports no error.
3. **A stale open corner after a tube is removed from a closed frame.** `bar_tubes` drops the removed tube's segment
   and the chain becomes open. The `Open` corner object between two remaining tubes still has both links, so
   `bar_chain` passes it to `build_chain`. That raises "Only a closed frame has an open corner: …" and the bar is in
   error until it is edited: the panel falls back to `build_chain` without the pair (`_build_chain`) and
   `update_corners` resets `Open`.
   > Inferred: derived from reading the code, not reproduced.
4. **`Corners` and `Interlocks` are writable in the property editor**, unlike `Segments`, which is read-only
   (`FoldedBar.add_properties`). Taking a corner out by hand leaves the bar in error: "The corner between … has no
   Folded Corner object." (`bar_settings`). Marking two corners `Open` by hand makes `open_corner` use the first one.
5. **`UnfoldBarCommand.Activated`** opens transaction "Unfold Bar" and commits it without a `try`/abort. An exception
   in `make_unfolded_bar` would leave the transaction open. Recompute errors do not raise, so this needs an error
   outside `execute`.
